"""引用定位唯一收口校验。"""

import re

from .naming import anchor_label

MAX_QUOTE_CHARS = 200
_SENTENCE_MARKS = "。！？；.!?;"


def normalize_quote(text):
    return re.sub(r"\s+", " ", text or "").strip()


def _match_key(text):
    return re.sub(r"\s+", "", text or "")


def _truncate(quote, limit=MAX_QUOTE_CHARS):
    value = normalize_quote(quote)
    if len(value) <= limit:
        return value
    for index in range(limit, max(0, limit - 40), -1):
        if value[index - 1 : index] in _SENTENCE_MARKS:
            return value[:index]
    return value[:limit]


def verify(anchor, context):
    if not isinstance(anchor, dict):
        return None
    paper_id = anchor.get("paper_id")
    page = anchor.get("page")
    para = anchor.get("para")
    if not paper_id or not context.is_readable(paper_id):
        return None
    total = context.page_count(paper_id)
    if not isinstance(page, int) or page < 1 or page > total:
        return None
    if not isinstance(para, int) or para < 1:
        return None
    text = context.paragraph(paper_id, page, para)
    if text is None:
        return None
    quote = _truncate(anchor.get("quote") or "")
    if not quote:
        return None
    if _match_key(quote) not in _match_key(text):
        return None
    return {
        "paper_id": paper_id,
        "page": page,
        "para": para,
        "quote": quote,
        "verified": True,
        "label": anchor_label(paper_id, page, para),
    }


def verify_all(anchors, context):
    valid = []
    rejected = []
    for anchor in anchors or []:
        result = verify(anchor, context)
        if result:
            valid.append(result)
        else:
            rejected.append(anchor)
    return valid, rejected