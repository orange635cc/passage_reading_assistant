"""r17：元数据增强识别（模型开头/结尾抽取 + 文件名 + 首页兜底 + 历史批次懒补齐）。

采用方案 B：仅新增本模块，复用 meta_service.extract_metadata 作规则兜底，
不修改 app/meta_service.py；外发仅论文开头/结尾裁剪片段，离线零外发。
"""

import json
import os
import re
import threading
from datetime import datetime

from infra import clock, llm_client, logger
from infra.errors import AppError
from infra.writer import WRITER

from . import config_service, meta_service, repo

META_AI_EXTRACT_ENABLED = True
META_HEAD_CHARS = 2000
META_TAIL_CHARS = 1000

UNKNOWN = "未识别"

_INSTRUCTION = (
    "仅根据下列论文开头与结尾片段抽取元数据"
    "（标题/作者/年份/出版物/DOI），输出 JSON；"
    "片段中没有的字段填 null，不得编造或补全片段外信息。"
)

_YEAR = re.compile(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)")
_DOI = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
_AUTHOR_SEP = re.compile(r"[、,，;；]|(?:\band\b)|&")
_AUTHOR_ETAL = re.compile(r"(?:等|et\s+al\.?|et\s+al)", re.I)

_VENUE_WHITELIST = frozenset(
    {
        "cvpr", "iccv", "eccv", "neurips", "nips", "icml", "iclr",
        "acl", "emnlp", "naacl", "coling", "sigir", "kdd", "www",
        "aaai", "ijcai", "tpami", "jmlr", "ieee", "acm",
        "springer", "elsevier",
    }
)

_STATUSES = ("readable", "failed", "unsupported", "interrupted")
_FIELDS = ("title", "authors", "year", "venue", "doi")

_INFLIGHT = set()
_LOCK = threading.Lock()


def _current_year():
    return datetime.now().year


def _gate():
    """双因子门控：代码级常量 且 运行时模型可用。"""
    if not META_AI_EXTRACT_ENABLED:
        return {"ok": False, "reason": "disabled_by_constant"}
    cfg = config_service.model_config_internal()
    if not cfg.get("enabled"):
        return {"ok": False, "reason": "model_unavailable"}
    return {"ok": True, "reason": None}


def _joined(paragraphs):
    return "\n".join(
        str(paragraph.get("text") or "") for paragraph in (paragraphs or [])
    )


def build_model_prompt(paragraphs):
    """返回 (instruction, head, tail)；head 为正文前缀、tail 为后缀，总长受 3000 截断。"""
    instruction = _INSTRUCTION
    full = _joined(paragraphs)
    budget = max(0, llm_client.MAX_PROMPT_CHARS - len(instruction) - 2)
    if len(full) <= budget:
        return instruction, full[:META_HEAD_CHARS], ""
    tail_len = min(META_TAIL_CHARS, budget)
    head_len = min(META_HEAD_CHARS, max(0, budget - tail_len))
    head = full[:head_len]
    tail = full[-tail_len:] if tail_len > 0 else ""
    return instruction, head, tail


def _extract_json_object(text):
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return None


def _normalize_authors(value):
    if isinstance(value, str):
        value = [part.strip() for part in _AUTHOR_SEP.split(value) if part.strip()]
    if not isinstance(value, list):
        return []
    authors = []
    for name in value:
        text = str(name).strip()
        if text and len(text) <= 100:
            authors.append(text)
    return authors


def parse_model_payload(raw):
    """解析模型返回；容错 JSON、校验年份/DOI，无有效字段返回 None。"""
    data = raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            fragment = _extract_json_object(raw)
            if fragment is None:
                return None
            try:
                data = json.loads(fragment)
            except (ValueError, TypeError):
                return None
    if not isinstance(data, dict):
        return None
    out = {}
    title = data.get("title")
    if isinstance(title, str) and title.strip():
        out["title"] = title.strip()
    authors = _normalize_authors(data.get("authors"))
    if authors:
        out["authors"] = authors
    try:
        year_value = int(data.get("year"))
    except (TypeError, ValueError):
        year_value = None
    if year_value is not None and 1900 <= year_value <= _current_year():
        out["year"] = year_value
    venue = data.get("venue")
    if isinstance(venue, str) and venue.strip():
        out["venue"] = venue.strip()
    doi = data.get("doi")
    if isinstance(doi, str):
        match = _DOI.search(doi)
        if match:
            out["doi"] = match.group(0)
    return out or None

def _split_authors(text):
    cleaned = _AUTHOR_ETAL.sub(" ", str(text or ""))
    authors = []
    for part in _AUTHOR_SEP.split(cleaned):
        name = part.strip().strip(".")
        if name and len(name) <= 100:
            authors.append(name)
    return authors


def parse_filename_hint(file_name):
    """从文件名解析作者/年份/标题/期刊线索；绝不返回 DOI。"""
    if not isinstance(file_name, str) or not file_name.strip():
        return {}
    name = os.path.basename(file_name.strip())
    if name.lower().endswith(".pdf"):
        name = name[:-4]
    name = name.strip()
    if not name:
        return {}
    hint = {}
    if " - " in name:
        parts = [part.strip() for part in name.split(" - ") if part.strip()]
        if not parts:
            return {}
        year_index = None
        for index, part in enumerate(parts):
            match = _YEAR.search(part)
            if match and match.group(0) == part.strip():
                year_value = int(match.group(0))
                if 1900 <= year_value <= _current_year():
                    year_index = index
                    hint["year"] = year_value
                    break
        if year_index is not None:
            if 0 < year_index < len(parts) - 1:
                authors = _split_authors(" - ".join(parts[:year_index]))
                if authors:
                    hint["authors"] = authors
                title = " - ".join(parts[year_index + 1 :]).strip()
                if title:
                    hint["title"] = title
            elif year_index == 0:
                title = " - ".join(parts[1:]).strip()
                if title:
                    hint["title"] = title
            else:
                title = " - ".join(parts[:year_index]).strip()
                if title:
                    hint["title"] = title
        elif len(parts) >= 2:
            first = parts[0]
            if _AUTHOR_ETAL.search(first) or _AUTHOR_SEP.search(first):
                authors = _split_authors(first)
                if authors:
                    hint["authors"] = authors
                title = " - ".join(parts[1:]).strip()
                if title:
                    hint["title"] = title
            else:
                hint["title"] = " - ".join(parts).strip()
        else:
            hint["title"] = parts[0]
    else:
        tokens = [token for token in re.split(r"[_]+", name) if token]
        for token in tokens:
            if token.lower() in _VENUE_WHITELIST:
                hint["venue"] = token
                break
        for token in tokens:
            match = _YEAR.search(token)
            if match and 1900 <= int(match.group(0)) <= _current_year():
                hint["year"] = int(match.group(0))
                break
    if not hint.get("title"):
        hint.pop("title", None)
    return hint

def _is_empty(value):
    if value is None:
        return True
    if isinstance(value, (list, tuple, dict)) and not value:
        return True
    if isinstance(value, str) and (not value.strip() or value == UNKNOWN):
        return True
    return False


def merge_fields(homepage_meta, filename_hint, model_meta, existing=None):
    """逐字段优先级 user > model > filename > homepage；冲突并列登记不择优。"""
    homepage_meta = homepage_meta or {}
    filename_hint = filename_hint or {}
    model_meta = model_meta or {}
    existing = existing or {}
    existing_sources = existing.get("sources") or {}
    result = {}
    sources = {}
    conflicts = []
    for field in _FIELDS:
        if existing_sources.get(field) == "user":
            result[field] = existing.get(field)
            sources[field] = "user"
            continue
        candidates = []
        for source, data in (
            ("model", model_meta),
            ("filename", filename_hint),
            ("homepage", homepage_meta),
        ):
            value = data.get(field)
            if not _is_empty(value):
                candidates.append((source, value))
        if not candidates:
            result[field] = [] if field == "authors" else UNKNOWN
            sources[field] = UNKNOWN
            continue
        chosen_source, chosen_value = candidates[0]
        result[field] = chosen_value
        sources[field] = chosen_source
        distinct = []
        for source, value in candidates:
            if all(value != previous for _source, previous in distinct):
                distinct.append((source, value))
        if len(distinct) >= 2:
            conflicts.append(
                {
                    "field": field,
                    "values": [distinct[0][1], distinct[1][1]],
                    "sources": [distinct[0][0], distinct[1][0]],
                    "needs_confirm": True,
                }
            )
    result["sources"] = sources
    result["conflicts"] = conflicts
    return result, sources, conflicts


def extract_and_enrich(batch, paper, paragraphs, file_name, existing=None):
    """入库增强入口：门控不过直接规则兜底且零外发；否则模型抽取后合并。"""
    homepage_meta = meta_service.extract_metadata(paragraphs, file_name)
    if not _gate()["ok"]:
        return homepage_meta
    filename_hint = parse_filename_hint(file_name)
    instruction, head, tail = build_model_prompt(paragraphs)
    cfg = config_service.model_config_internal()
    model_meta = None
    try:
        raw = llm_client.complete(cfg, instruction, [head, tail])
        model_meta = parse_model_payload(raw)
    except AppError as exc:
        logger.get_logger().warning("meta_enrich status=%s", exc.code)
        model_meta = None
    except Exception as exc:  # noqa: BLE001
        logger.get_logger().warning(
            "meta_enrich status=error detail=%s", type(exc).__name__
        )
        model_meta = None
    meta, _sources, _conflicts = merge_fields(
        homepage_meta, filename_hint, model_meta, existing
    )
    return meta


def ensure_batch_enriched(batch):
    """历史批次查询期懒补齐：ai_attempted 缓存命中零调用，单篇只补一次。"""
    result = {"enriched": 0, "attempted": 0, "skipped": 0}
    batch_id = batch.get("batch_id")
    for paper in batch.get("papers", []):
        if paper.get("status") not in _STATUSES:
            continue
        paper_id = paper.get("paper_id")
        if not batch_id or not paper_id:
            continue
        try:
            detail = repo.load_paper(batch_id, paper_id)
        except AppError:
            result["skipped"] += 1
            continue
        meta = detail.get("meta") or {}
        if meta.get("ai_attempted") is True:
            continue
        if not _gate()["ok"]:
            meta["enrich_status"] = "skipped"
            detail["meta"] = meta
            repo.save_paper(batch_id, paper_id, detail)
            result["skipped"] += 1
            continue
        key = (batch_id, paper_id)
        with _LOCK:
            if key in _INFLIGHT:
                continue
            _INFLIGHT.add(key)
        try:
            paragraphs = repo.load_paragraphs(batch_id, paper_id)
            enriched = extract_and_enrich(
                batch, paper, paragraphs, paper.get("file_name"), existing=meta
            )
            enriched["ai_attempted"] = True
            enriched["ai_enriched_at"] = clock.now_iso()
            enriched["enrich_status"] = "ok"
            def commit():
                current = repo.load_paper(batch_id, paper_id)
                if current.get("version") != detail.get("version"):
                    return
                current_meta = current.get("meta") or {}
                user_fields = set()
                for field, source in (current_meta.get("sources") or {}).items():
                    if source == "user":
                        enriched[field] = current_meta.get(field)
                        enriched.setdefault("sources", {})[field] = "user"
                        user_fields.add(field)
                enriched["conflicts"] = [c for c in enriched.get("conflicts", []) if c.get("field") not in user_fields]
                current["meta"] = enriched
                repo.save_paper(batch_id, paper_id, current)
                latest = repo.load_batch(batch_id)
                for entry in latest.get("papers", []):
                    if entry.get("paper_id") == paper_id and enriched.get("title") not in (None, "", UNKNOWN):
                        entry["title"] = enriched["title"]
                repo.save_batch(latest)

            WRITER.run_sync(commit)
            result["enriched"] += 1
            result["attempted"] += 1
        except Exception:  # noqa: BLE001
            logger.get_logger().warning(
                "meta_enrich batch=%s paper=%s status=failed", batch_id, paper_id
            )
            try:
                current = repo.load_paper(batch_id, paper_id)
            except AppError:
                continue
            current_meta = current.get("meta") or {}
            current_meta["ai_attempted"] = True
            current_meta["enrich_status"] = "failed"
            current_meta["ai_error"] = "enrich_failed"
            current["meta"] = current_meta
            repo.save_paper(batch_id, paper_id, current)
            result["attempted"] += 1
        finally:
            with _LOCK:
                _INFLIGHT.discard(key)
    return result
