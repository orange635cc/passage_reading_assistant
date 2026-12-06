"""可解释打分模型：BM25 变体 + 位置/栏目/邻近加权。"""

import math
from collections import Counter

from .tokenize import terms as split_terms

K1 = 1.2
B = 0.75

_HEADER_WEIGHT = 1.35
_ABSTRACT_WEIGHT = 1.20
_EDGE_WEIGHT = 1.15
_BODY_WEIGHT = 1.00

_CJK = "一-鿿"


def _section_weight(paragraph):
    hint = (paragraph.get("section_hint") or "").lower()
    if hint in ("title", "heading", "标题"):
        return _HEADER_WEIGHT
    if hint in ("abstract", "摘要"):
        return _ABSTRACT_WEIGHT
    if hint in ("introduction", "conclusion", "引言", "结论"):
        return _EDGE_WEIGHT
    return _BODY_WEIGHT


def _proximity_bonus(text, query_terms):
    positions = []
    for term in query_terms:
        found = text.find(term)
        if found >= 0:
            positions.append(found)
    if len(positions) >= 2:
        positions.sort()
        for index in range(len(positions) - 1):
            if positions[index + 1] - positions[index] <= 40:
                return 0.10
    return 0.0


def _column_bonus(paragraph, context):
    if not context:
        return 0.0
    columns = context.get("columns") if isinstance(context, dict) else None
    if not columns:
        return 0.0
    hint = paragraph.get("section_hint")
    if hint and hint in columns:
        return 0.15
    return 0.0


def rank(paragraphs, query_terms, context=None):
    count = len(paragraphs)
    if count == 0 or not query_terms:
        return []
    doc_terms = [split_terms(item.get("text", "")) for item in paragraphs]
    doc_tf = [Counter(item) for item in doc_terms]
    doc_len = [len(item) for item in doc_terms]
    avg_len = (sum(doc_len) / float(count)) or 1.0
    df = Counter()
    term_set = set(query_terms)
    for tf in doc_tf:
        for term in term_set:
            if term in tf:
                df[term] += 1
    results = []
    for index in range(count):
        score = 0.0
        for term in term_set:
            tf_value = doc_tf[index].get(term, 0)
            if not tf_value:
                continue
            idf = math.log(1.0 + (count - df[term] + 0.5) / (df[term] + 0.5))
            denom = tf_value + K1 * (1.0 - B + B * doc_len[index] / avg_len)
            score += idf * (tf_value * (K1 + 1.0)) / denom
        if score <= 0:
            continue
        position = _section_weight(paragraphs[index])
        proximity = _proximity_bonus(paragraphs[index].get("text", ""), query_terms)
        column = _column_bonus(paragraphs[index], context)
        total = score * position + proximity + column
        results.append(
            {
                "index": index,
                "score": total,
                "factors": {
                    "bm25": round(score, 6),
                    "position": position,
                    "proximity": proximity,
                    "column": column,
                },
            }
        )
    results.sort(key=lambda item: item["score"], reverse=True)
    return results