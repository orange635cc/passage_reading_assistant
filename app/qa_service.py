"""概念问答服务：检索摘录、出处校验、可选辅助理解、问答留痕。"""

import re

from core import anchor, naming
from core.lang import detect_lang
from core.retrieval import excerpt, overview, rank, thresholds
from core.retrieval.tokenize import expand_terms
from core.evidence import content_paragraphs
from infra import clock, llm_client
from infra.errors import AppError

from . import batch_service, config_service, repo, translate_service, vision_service

_CITATION_STATUS_ABSENT = "absent"

_OUT_OF_SCOPE = ["写正文", "续写", "扩写", "全文翻译", "润色", "改写", "重写", "降重", "生成一段正文"]

RECORD_CROSSLINGUAL_DEFAULTS = {
    "q_lang": None,
    "answer_lang": None,
    "scope_langs": None,
    "hit_mode_by_paper": None,
    "bridge_source": None,
    "degraded_reason": None,
    "outbound": {"assist_chars": 0, "enhance_chars": 0},
    "lexicon_version": None,
    "enhance": None,
}


def _record_with_defaults(record):
    item = dict(record or {})
    scope_papers = item.get("scope_papers") or []
    q_lang = item.get("q_lang")
    answer_lang = item.get("answer_lang") or q_lang or "zh"
    hit_mode = item.get("hit_mode_by_paper")
    if not isinstance(hit_mode, dict) or not hit_mode:
        hit_mode = {paper_id: "same_lang" for paper_id in scope_papers}
    outbound = item.get("outbound")
    if isinstance(outbound, dict):
        outbound = {
            "assist_chars": int(outbound.get("assist_chars") or 0),
            "enhance_chars": int(outbound.get("enhance_chars") or 0),
        }
    else:
        outbound = {"assist_chars": 0, "enhance_chars": 0}
    item["q_lang"] = q_lang
    item["answer_lang"] = answer_lang
    item["hit_mode_by_paper"] = hit_mode
    item["outbound"] = outbound
    item.setdefault("scope_langs", None)
    item.setdefault("bridge_source", None)
    item.setdefault("degraded_reason", None)
    item.setdefault("lexicon_version", None)
    item.setdefault("enhance", None)
    item.setdefault("translation_stats", None)
    return item


def _paper_title(batch, paper_id):
    for paper in batch.get("papers", []):
        if paper["paper_id"] == paper_id:
            return paper.get("title") or paper_id
    return paper_id


def _resolve_scope(batch, paper_ids):
    readable = batch_service.readable_ids(batch)
    if paper_ids:
        scope = [paper_id for paper_id in paper_ids if paper_id in readable]
        if len(scope) != len(paper_ids):
            raise AppError("E_PAPER_NOT_READY", detail="指定论文中存在不可提问的论文")
        return scope
    return readable


_MAX_SELECTION_QUOTES = 3


def _selection_label(paper_id, page, para):
    if isinstance(para, int):
        return naming.anchor_label(paper_id, page, para)
    return "{} · 第 {} 页".format(paper_id, page)


def _prepare_selection_quotes(context, selection_quotes):
    """校验用户选区引用：论文不可读整体阻止；页/段落不符则拒用并回显原因。"""
    accepted = []
    rejected = []
    if not selection_quotes:
        return accepted, rejected
    if not isinstance(selection_quotes, list) or len(selection_quotes) > _MAX_SELECTION_QUOTES:
        raise AppError("E_FIELD_INVALID", detail={"sub": "quotes"})
    for item in selection_quotes:
        if not isinstance(item, dict):
            raise AppError("E_FIELD_INVALID", detail={"sub": "quotes"})
        paper_id = item.get("paper_id")
        page = item.get("page")
        para = item.get("para")
        quote = item.get("quote")
        if (
            not isinstance(paper_id, str)
            or not paper_id
            or not isinstance(page, int)
            or isinstance(page, bool)
            or page < 1
            or not isinstance(quote, str)
            or not (1 <= len(quote) <= anchor.MAX_QUOTE_CHARS)
        ):
            raise AppError("E_FIELD_INVALID", detail={"sub": "quotes"})
        if para is not None and (
            not isinstance(para, int) or isinstance(para, bool) or para < 1
        ):
            raise AppError("E_FIELD_INVALID", detail={"sub": "quotes"})
        if not context.is_readable(paper_id):
            raise AppError("E_PAPER_NOT_READY", detail="引用论文不可读")
        entry = {
            "paper_id": paper_id,
            "page": page,
            "para": para,
            "quote": quote,
            "label": _selection_label(paper_id, page, para),
            "verified": False,
        }
        if page > context.page_count(paper_id):
            entry["rejected_reason"] = "page_out_of_range"
            rejected.append(entry)
            continue
        if para is not None:
            text = context.paragraph(paper_id, page, para)
            if text is None or anchor._match_key(quote) not in anchor._match_key(text):
                entry["rejected_reason"] = "para_mismatch"
                rejected.append(entry)
                continue
            entry["verified"] = True
        accepted.append(entry)
    return accepted, rejected


def _maybe_assist(result, question, selection_quotes=None):
    cfg = config_service.model_config_internal()
    if not cfg.get("enabled") or cfg.get("offline"):
        return result
    quote_texts = [
        item.get("quote")
        for item in (selection_quotes or [])
        if isinstance(item.get("quote"), str) and item.get("quote")
    ]
    # Interleave papers so the generation context covers the same scope as retrieval.
    groups = result["groups"]
    selected_points = [group["points"][i]
        for i in range(max((len(group["points"]) for group in groups), default=0))
        for group in groups if i < len(group["points"])][:6]
    snippets = quote_texts + [point["text"] for point in selected_points]
    if not snippets:
        return result
    try:
        answer = llm_client.complete(cfg, question, snippets)
    except AppError:
        result["degraded"] = True
        result["notice"] = "辅助理解不可用，已降级为检索摘录模式。"
        return result
    citations = []
    for point in selected_points:
        for citation in point.get("citations", []):
            if citation not in citations:
                citations.append(citation)
    if result["groups"] and citations:
        summary = {"kind": "summary", "text": str(answer)[:300], "citations": citations}
        result["groups"][0]["points"].insert(0, summary)
        result["points"] = [point for group in result["groups"] for point in group["points"]]
        result["prompt_chars"] = min(llm_client.MAX_PROMPT_CHARS, len(question) + sum(len(s) + 1 for s in snippets))
        result["mode"] = "assist"
        result["notice"] = "辅助理解模式：在检索摘录基础上生成归纳性表述，均附出处。"
    return result


def _citation_id(citation):
    return "{}-{}-{}".format(
        citation.get("paper_id"), citation.get("page"), citation.get("para")
    )


def _plan_translations(batch_id, groups, citations):
    slots = []
    order = 0
    for group_index, group in enumerate(groups):
        for item_index, point in enumerate(group.get("points", [])):
            slots.append(
                translate_service.make_slot(
                    "qa",
                    group_index,
                    "point",
                    point.get("text", ""),
                    order,
                    index=item_index,
                )
            )
            order += 1
    seen = set()
    for citation in citations:
        citation_id = _citation_id(citation)
        if citation_id in seen:
            continue
        seen.add(citation_id)
        slots.append(
            translate_service.make_slot(
                "citation", citation_id, "quote", citation.get("quote", ""), order
            )
        )
        order += 1
    if not slots:
        return None
    return translate_service.plan("qa", slots, batch_id=batch_id)


def _apply_translations(result, planned):
    hits = planned.get("hits") or {}
    summary = planned.get("summary") or {}
    if not summary.get("enabled", True):
        return
    for group_index, group in enumerate(result.get("groups", [])):
        for item_index, point in enumerate(group.get("points", [])):
            hit = hits.get("qa:{}:{}".format(group_index, item_index))
            if hit and hit.get("status") not in ("absent", "skipped"):
                point["translation"] = {
                    "status": hit.get("status"),
                    "text": hit.get("text"),
                    "chars": int(hit.get("chars") or 0),
                    "engine": hit.get("engine"),
                }
    for citation in result.get("citations", []):
        hit = hits.get("citation:" + _citation_id(citation))
        if not hit:
            continue
        citation["quote_translation"] = (
            hit.get("text") if hit.get("status") == "ok" else None
        )
        citation["translation_status"] = hit.get("status")
        citation["translation_lang"] = "zh"
        citation["translation_meta"] = {
            "chars": int(hit.get("chars") or 0),
            "engine": hit.get("engine"),
            "truncated": bool(hit.get("truncated")),
        }
    result["translation_summary"] = summary


def _translation_stats(summary):
    return {
        "total": int(summary.get("total") or 0),
        "ok": int(summary.get("ok") or 0),
        "quota_exceeded": int(summary.get("quota_exceeded") or 0),
        "failed": int(summary.get("failed") or 0),
        "chars": int(summary.get("chars") or 0),
    }


def ask(
    batch,
    question,
    paper_ids=None,
    session_id=None,
    mode="auto",
    max_quotes=None,
    selection_quotes=None,
    purpose=None,
    images=None,
    vision=None,
):
    # 视觉解析短路：不检索、不写 QARecord/trace、不落盘（r16 5.4）。
    if purpose == "visual":
        return {
            "vision": vision_service.parse_page(
                batch, {"images": images or [], "vision": vision or {}}
            )
        }
    if not isinstance(question, str):
        raise AppError("E_QA_INPUT", detail="问题必须为字符串")
    if paper_ids is not None and (not isinstance(paper_ids, list) or any(not isinstance(pid, str) for pid in paper_ids)):
        raise AppError("E_QA_INPUT", detail="paper_ids 必须为论文编号数组")
    question = question.strip()
    if not (1 <= len(question) <= 500):
        raise AppError("E_QA_INPUT", detail="问题需为 1-500 字")
    lowered = question.lower()
    for pattern in _OUT_OF_SCOPE:
        if pattern in lowered:
            raise AppError("E_OUT_OF_SCOPE", detail="不生成或改写论文正文")
    lang_info = detect_lang(question)
    if lang_info["refuse_translation"]:
        raise AppError("E_OUT_OF_SCOPE", detail="仅支持基于原文的问答与结构化整理")
    scope = _resolve_scope(batch, paper_ids)
    if not scope:
        raise AppError("E_PAPER_NOT_READY", detail="批次内没有可提问论文")
    if mode == "model":
        from .model_reading import answer
        return answer(batch, question, scope, selection_quotes)
    context = repo.build_context(batch)
    accepted_quotes, rejected_quotes = _prepare_selection_quotes(context, selection_quotes)
    query_terms = expand_terms(question)
    try:
        limit = thresholds.MAX_QUOTES if max_quotes is None else max(1, min(int(max_quotes), thresholds.MAX_QUOTES))
    except (ValueError, TypeError):
        raise AppError("E_QA_INPUT", detail="max_quotes 必须为整数")
    page_match = re.search(r"第\s*(\d+)\s*页|\bpage\s+(\d+)\b", question, re.I)
    requested_page = int(next(value for value in page_match.groups() if value)) if page_match else None
    groups = []
    citations = []
    pages_searched = 0
    total_chars = 0
    total_quotes = 0
    # r10 概览分派（OV-1）：本地规则识别概览问题 → 概览证据检索路径；
    # 普通问题走下方既有词面循环（原逻辑零位移，仅加 guard）。
    overview_mode = (
        requested_page is None and overview.OVERVIEW_ENABLED and overview.is_overview_question(question)
    )
    if overview_mode:
        groups, citations, pages_searched, total_quotes, total_chars = (
            _overview_retrieve(batch, scope, context, query_terms, limit)
        )
    for paper_id in scope:
        if overview_mode:
            break
        pages_searched += context.page_count(paper_id)
        paragraphs = content_paragraphs(context.paragraphs(paper_id))
        if requested_page is not None:
            paragraphs = [p for p in paragraphs if p.get("page") == requested_page]
        ranked = rank.rank(paragraphs, query_terms)
        if not ranked or ranked[0]["score"] < thresholds.RELATIVE_THRESHOLD:
            continue
        points = []
        paper_chars = 0
        paper_budget = max(1, thresholds.MAX_TOTAL_QUOTE_CHARS // len(scope))
        paper_limit = min(limit, max(1, thresholds.MAX_QUOTES // len(scope)))
        for candidate in ranked[:paper_limit]:
            if paper_budget - paper_chars < 40:
                break
            if total_quotes >= thresholds.MAX_QUOTES:
                break
            paragraph = paragraphs[candidate["index"]]
            quote = excerpt.clip(
                paragraph.get("text", ""), query_terms[0] if query_terms else "", min(thresholds.MAX_QUOTE_CHARS, paper_budget - paper_chars)
            )
            if not quote:
                continue
            if total_chars + len(quote) > thresholds.MAX_TOTAL_QUOTE_CHARS:
                break
            anchor_obj = {
                "paper_id": paper_id,
                "page": paragraph["page"],
                "para": paragraph["para"],
                "quote": quote,
            }
            valid, _rejected = anchor.verify_all([anchor_obj], context)
            if not valid:
                continue
            points.append({"kind": "quote", "text": quote, "citations": valid})
            citations.extend(valid)
            total_quotes += 1
            total_chars += len(quote)
            paper_chars += len(quote)
            if paper_chars >= paper_budget:
                break
        if points:
            groups.append({"paper_id": paper_id, "title": _paper_title(batch, paper_id), "points": points})
    determination = "hit" if groups else "out_of_scope"
    if groups:
        notice = "检索摘录模式：仅返回原文逐字摘录，未生成改写内容。"
    else:
        notice = "未在已入库论文中找到依据（已检索 {} 篇论文，共 {} 页）。".format(len(scope), pages_searched)
    result = {
        "mode": "retrieval",
        "retrieval_strategy": "overview" if overview_mode else "lexical",
        "degraded": False,
        "scope": {"papers": scope, "pages_searched": pages_searched, "determination": determination},
        "groups": groups,
        "points": [point for group in groups for point in group["points"]],
        "citations": citations,
        "notice": notice,
    }
    if selection_quotes:
        result["selection_quotes"] = accepted_quotes + rejected_quotes
    if mode in ("assist", "auto") and groups:
        result = _maybe_assist(result, question, accepted_quotes)
    translation_stats = None
    planned = _plan_translations(batch["batch_id"], groups, citations)
    if planned is not None:
        _apply_translations(result, planned)
        if (planned.get("summary") or {}).get("enabled", True):
            translation_stats = _translation_stats(planned["summary"])
    record_id = naming.record_id()
    record = {
        "type": "qa",
        "record_id": record_id,
        "question": question,
        "session_id": session_id,
        "scope_papers": scope,
        "determination": determination,
        "mode": result["mode"],
        "strategy": "overview" if overview_mode else "lexical",
        "occurred_at": clock.now_iso(),
        "prompt_chars": result.get("prompt_chars", 0),
        "citation_count": len(citations),
    }
    if translation_stats is not None:
        record["translation_stats"] = translation_stats
    repo.append_record(batch["batch_id"], record)
    result["record_id"] = record_id
    return result


def _overview_retrieve(batch, scope, context, query_terms, limit):
    """概览证据检索（r10 组5：OV-2/OV-4/OV-10）。

    - 候选池 = overview.overview_candidates 定向区段（摘要/引言/贡献/
      结论/front），不要求问题原词出现在正文（OV-2）；
    - 检索词 = OVERVIEW_SEED_TERMS ∪ query_terms 复合（处理概览+主题
      边界）；rank/excerpt/anchor 全部复用既有实现，打分公式与阈值
      常量零改动（OV-10），相关性判定不得低于既有阈值（RELATIVE_
      THRESHOLD 原值）；
    - 逐篇预算均分（OV-4）：per_paper 配额保证每篇都有输出机会，
      单篇不能独占全量；同时保留既有全局封顶（MAX_QUOTES /
      MAX_TOTAL_QUOTE_CHARS 语义不变，RB-2）。
    无命中的篇目按证据不足跳过（不影响其他篇）；全篇无命中时返回
    空集合（由 ask 按既有无依据口径处理，不调模型，OV-6/OV-7）。
    """
    groups = []
    citations = []
    pages_searched = 0
    total_quotes = 0
    total_chars = 0
    paper_count = max(1, len(scope))
    per_paper_quotes = min(max(1, thresholds.MAX_QUOTES // paper_count), limit)
    per_paper_chars = max(1, thresholds.MAX_TOTAL_QUOTE_CHARS // paper_count)
    combined_terms = [term for term in (query_terms or []) if term]
    for term in overview.OVERVIEW_SEED_TERMS:
        if term not in combined_terms:
            combined_terms.append(term)
    for paper_id in scope:
        pages_searched += context.page_count(paper_id)
        paragraphs = overview.overview_candidates(context.paragraphs(paper_id))
        if not paragraphs:
            continue
        ranked = rank.rank(paragraphs, combined_terms)
        if not ranked or ranked[0]["score"] < thresholds.RELATIVE_THRESHOLD:
            continue
        points = []
        paper_quotes = 0
        paper_chars = 0
        for candidate in ranked:
            if paper_quotes >= per_paper_quotes:
                break
            if total_quotes >= thresholds.MAX_QUOTES:
                break
            paragraph = paragraphs[candidate["index"]]
            quote = excerpt.clip(
                paragraph.get("text", ""), "", thresholds.MAX_QUOTE_CHARS
            )
            if not quote:
                continue
            if paper_chars + len(quote) > per_paper_chars:
                continue
            if total_chars + len(quote) > thresholds.MAX_TOTAL_QUOTE_CHARS:
                break
            anchor_obj = {
                "paper_id": paper_id,
                "page": paragraph["page"],
                "para": paragraph["para"],
                "quote": quote,
            }
            valid, _rejected = anchor.verify_all([anchor_obj], context)
            if not valid:
                continue
            points.append({"kind": "quote", "text": quote, "citations": valid})
            citations.extend(valid)
            paper_quotes += 1
            paper_chars += len(quote)
            total_quotes += 1
            total_chars += len(quote)
        if points:
            groups.append(
                {"paper_id": paper_id, "title": _paper_title(batch, paper_id), "points": points}
            )
    return groups, citations, pages_searched, total_quotes, total_chars


def get_passage(batch, paper_id, page, para):
    context = repo.build_context(batch)
    if not context.is_readable(paper_id):
        raise AppError("E_PAPER_NOT_READY", detail="论文不可提问")
    if not isinstance(page, int) or page < 1 or page > context.page_count(paper_id):
        raise AppError("E_NOT_FOUND", detail="页码超出范围")
    text = context.paragraph(paper_id, page, para)
    if text is None:
        raise AppError("E_NOT_FOUND", detail="该页不存在此段落")
    page_paragraphs = [item for item in context.paragraphs(paper_id) if int(item.get("page", 0)) == page]
    return {
        "paper_id": paper_id,
        "page": page,
        "para": para,
        "label": naming.anchor_label(paper_id, page, para),
        "text": text,
        "page_para_count": len(page_paragraphs),
        "printed_page_label": None,
    }


def list_qa_records(batch_id, limit=200):
    return [
        _record_with_defaults(record)
        for record in repo.read_records(batch_id, record_type="qa", limit=limit)
    ]
