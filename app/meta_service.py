"""元数据识别、冲突检测、查询、补充与变更留痕。"""

import re
from datetime import datetime
from core.pdfread.xref import Document
from core.pdfread.errors import PdfError

from infra import clock
from infra.errors import AppError
from infra.writer import WRITER

from . import repo

_YEAR = re.compile(r"(?<![A-Za-z0-9])(19\d{2}|20\d{2})(?![A-Za-z0-9])")
_URL = re.compile(r"(?:https?://|www\.)\S+|\b\S*\.[a-zA-Z]{2,}(?:/\S*)?", re.I)
_DOI = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")

_EDITABLE_FIELDS = {"title", "authors", "year", "venue", "doi"}
UNKNOWN = "未识别"


def _current_year():
    return datetime.now().year


def _extract_year(text):
    for match in _YEAR.finditer(_URL.sub(" ", text or "")):
        year = int(match.group(1))
        if 1900 <= year <= _current_year():
            return year
    return UNKNOWN


def _extract_doi(text):
    match = _DOI.search(text or "")
    return match.group(0) if match else UNKNOWN


def _extract_authors(text):
    for line in (text or "").split("\n"):
        cleaned = line.strip()
        if not cleaned:
            continue
        marker = re.search(r"(作者|Authors?)[:：]", cleaned)
        if marker:
            raw = cleaned[marker.end() :].strip()
            parts = re.split(r"[,，、;；]", raw)
            authors = [part.strip() for part in parts if part.strip()]
            if authors:
                return authors
    return []


def _extract_venue(text):
    lowered = (text or "").lower()
    for marker in ("发表于", "published in", "期刊", "conference", "proceedings", "journal"):
        if marker in lowered:
            index = lowered.find(marker)
            snippet = (text or "")[index : index + 120].strip()
            return snippet
    return UNKNOWN


def extract_metadata(paragraphs, filename=None):
    head = "\n".join(paragraph.get("text", "") for paragraph in (paragraphs or [])[:5])
    title = UNKNOWN
    for paragraph in paragraphs or []:
        text = (paragraph.get("text") or "").strip()
        if len(text) >= 6:
            title = text[:200]
            break
    authors = _extract_authors(head)
    year = _extract_year(head)
    venue = _extract_venue(head)
    doi = _extract_doi(head)
    sources = {
        "title": "auto_homepage",
        "authors": "auto_homepage" if authors else "未识别",
        "year": "auto_homepage" if isinstance(year, int) else "未识别",
        "venue": "auto_homepage" if venue != UNKNOWN else "未识别",
        "doi": "auto_homepage" if doi != UNKNOWN else "未识别",
    }
    return {
        "title": title,
        "authors": authors,
        "year": year,
        "venue": venue,
        "doi": doi,
        "sources": sources,
        "conflicts": [],
    }


def extract_file_properties(data):
    """Read the PDF Info dictionary locally; creation dates are not publication years."""
    try:
        document = Document(data)
        info = document.resolve(document.trailer.get("Info"))
        if not isinstance(info, dict):
            matches = list(re.finditer(rb"/Info\s+(\d+)\s+\d+\s+R", data))
            info = document.get(int(matches[-1].group(1))) if matches else {}
        if not isinstance(info, dict):
            return {}
        def decode(value):
            if not isinstance(value, bytes):
                return value.strip() if isinstance(value, str) else ""
            if value.startswith(b"\xfe\xff"):
                return value[2:].decode("utf-16-be", "replace").strip()
            if value.startswith(b"\xff\xfe"):
                return value[2:].decode("utf-16-le", "replace").strip()
            try:
                return value.decode("utf-8").strip()
            except UnicodeDecodeError:
                return value.decode("latin-1").strip()
        output = {}
        title = decode(info.get("Title"))
        authors = decode(info.get("Author"))
        subject = decode(info.get("Subject"))
        if title:
            output["title"] = title[:200]
        if authors:
            output["authors"] = [part.strip() for part in re.split(r";|\band\b", authors) if part.strip()]
        if "computer vision and pattern recognition" in subject.lower():
            output["venue"] = "CVPR"
        elif any(word in subject.lower() for word in ("conference", "journal", "proceedings")):
            output["venue"] = subject[:200]
        return output
    except (PdfError, ValueError, TypeError, KeyError, IndexError):
        return {}


def refresh_file_properties(batch_id, paper_id, detail):
    from . import source_service
    if (detail.get("meta") or {}).get("fileprops_checked") or not source_service.has_source(batch_id, paper_id):
        return detail
    properties = extract_file_properties(source_service.read_source(batch_id, paper_id))
    def save():
        latest = repo.load_paper(batch_id, paper_id)
        meta = latest.setdefault("meta", {})
        for field, value in properties.items():
            if (meta.get("sources") or {}).get(field) not in ("user", "model"):
                meta[field] = value
                meta.setdefault("sources", {})[field] = "auto_fileprop"
                meta["conflicts"] = [c for c in meta.get("conflicts", []) if c.get("field") != field]
        meta["fileprops_checked"] = True
        repo.save_paper(batch_id, paper_id, latest)
        if "title" in properties and meta.get("title"):
            batch = repo.load_batch(batch_id)
            for paper in batch.get("papers", []):
                if paper["paper_id"] == paper_id:
                    paper["title"] = meta["title"]
            repo.save_batch(batch)
        return latest
    return WRITER.run_sync(save)


def detect_conflicts(homepage_meta, fileprop_meta):
    conflicts = []
    for field in ("title", "authors", "year", "venue"):
        left = homepage_meta.get(field)
        right = (fileprop_meta or {}).get(field)
        if right in (None, "", UNKNOWN):
            continue
        if left not in (None, "", UNKNOWN) and left != right:
            conflicts.append({"field": field, "values": [left, right], "needs_confirm": True})
    homepage_meta["conflicts"] = conflicts
    return conflicts


def _filter_match(item, filters):
    meta = item.get("meta", {})
    query = (filters.get("q") or "").strip().lower()
    if query and query not in str(meta.get("title", "")).lower():
        return False
    author = (filters.get("author") or "").strip()
    if author and not any(author.casefold() in str(name).casefold() for name in meta.get("authors", [])):
        return False
    year = filters.get("year")
    if year and str(meta.get("year")) != str(year):
        return False
    venue = (filters.get("venue") or "").strip()
    if venue and venue.lower() not in str(meta.get("venue", "")).lower():
        return False
    status = filters.get("status")
    if status and item.get("status") != status:
        return False
    return True


def query_metadata(batch, filters=None, limit=50, offset=0):
    filters = filters or {}
    items = []
    for paper in batch.get("papers", []):
        if paper.get("status") not in ("readable", "failed", "unsupported", "interrupted"):
            continue
        try:
            detail = repo.load_paper(batch["batch_id"], paper["paper_id"])
            detail = refresh_file_properties(batch["batch_id"], paper["paper_id"], detail)
        except AppError:
            detail = {"meta": {}}
        item = {
            "paper_id": paper["paper_id"],
            "status": paper.get("status"),
            "meta": detail.get("meta", {}),
            "sources": (detail.get("meta") or {}).get("sources", {}),
            "conflicts": (detail.get("meta") or {}).get("conflicts", []),
            "similar_to": [],
        }
        if _filter_match(item, filters):
            items.append(item)
    total = len(items)
    limit = max(1, min(int(limit or 50), 200))
    offset = max(0, int(offset or 0))
    return {"items": items[offset : offset + limit], "total": total, "limit": limit, "offset": offset}


def _validate_field(field, value):
    if field == "year":
        if value in (None, "", UNKNOWN):
            return UNKNOWN
        if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
            raise AppError("E_FIELD_INVALID", detail="年份必须为四位数字")
        try:
            year = int(value)
        except (TypeError, ValueError):
            raise AppError("E_FIELD_INVALID", detail="年份必须为四位数字")
        if not (1900 <= year <= _current_year()):
            raise AppError("E_FIELD_INVALID", detail="年份超出范围")
        return year
    if field == "authors":
        if isinstance(value, str):
            value = [part.strip() for part in re.split(r"[,，、;；]", value) if part.strip()]
        if not isinstance(value, list):
            raise AppError("E_FIELD_INVALID", detail="作者必须为列表")
        for name in value:
            if not isinstance(name, str) or not name.strip():
                raise AppError("E_FIELD_INVALID", detail="作者姓名必须为非空字符串")
            if len(name) > 100:
                raise AppError("E_FIELD_INVALID", detail="单个作者超过 100 字符")
        return [name.strip() for name in value]
    if field == "title":
        text = str(value or "").strip()
        if not text:
            raise AppError("E_FIELD_INVALID", detail="标题不能为空")
        return text
    if field == "venue":
        text = str(value or "").strip()
        if len(text) > 200:
            raise AppError("E_FIELD_INVALID", detail="出版物超过 200 字符")
        return text
    if field == "doi":
        return str(value or "").strip() or UNKNOWN
    raise AppError("E_FIELD_INVALID", detail="字段不在白名单内: " + str(field))


def update_metadata(batch, paper_id, fields):
    if not isinstance(fields, dict) or not fields:
        raise AppError("E_FIELD_INVALID", detail="fields 不能为空")

    def update():
        detail = repo.load_paper(batch["batch_id"], paper_id)
        meta = detail.get("meta") or {}
        changes = []
        for field, value in fields.items():
            if field not in _EDITABLE_FIELDS:
                raise AppError("E_FIELD_INVALID", detail="字段不允许修改: " + str(field))
            normalized = _validate_field(field, value)
            old_value = meta.get(field)
            meta[field] = normalized
            meta.setdefault("sources", {})[field] = "user"
            changes.append({"field": field, "old_value": old_value, "new_value": normalized, "source": "user"})
        meta["conflicts"] = [
            conflict for conflict in meta.get("conflicts", []) if conflict.get("field") not in fields
        ]
        detail["meta"] = meta
        repo.save_paper(batch["batch_id"], paper_id, detail)
        if "title" in fields:
            latest = repo.load_batch(batch["batch_id"])
            for paper in latest.get("papers", []):
                if paper["paper_id"] == paper_id:
                    paper["title"] = meta["title"]
            repo.save_batch(latest)
            for table in repo.list_tables(batch["batch_id"]):
                for column in table.get("columns", []):
                    if column.get("paper_id") == paper_id:
                        column["title_short"] = meta["title"][:40]
                repo.save_table(batch["batch_id"], table)
        for card in repo.list_cards(batch["batch_id"]):
            if card.get("header", {}).get("paper_id") == paper_id:
                for field in ("title", "authors", "year", "venue"):
                    if field in fields:
                        card["header"][field] = meta[field]
                repo.save_card(batch["batch_id"], card)
        for change in changes:
            change["changed_at"] = clock.now_iso()
            repo.append_record(
                batch["batch_id"],
                {"type": "meta_change", "paper_id": paper_id, "occurred_at": change["changed_at"], **change},
            )
        return detail

    return WRITER.run_sync(update)
