"""阅读质量验收检查器（r8 组 6）：片段命中 / 禁止跨栏连接 / 图表页识别。

数据与逻辑解耦（DFX 4.4.3）：片段清单与连接对清单为独立 JSON 数据
（tests/fixtures/sage_p8_fragments.json / sage_p8_joins.json），追加新
案例无需改动本模块。
"""

import re


def _norm_for_match(text):
    """句子匹配规范化：合并断词（"- " 跨行）、折叠空白。

    与 real_pdf_acceptance._norm_for_match 保持同一口径（复制常量，
    避免验收脚本与检查器相互导入造成循环依赖）。
    """
    text = re.sub(r"-\s*\n\s*", "", text)
    text = re.sub(r"-\s+(?=[a-z])", "", text)
    return re.sub(r"\s+", " ", text).strip()


def check_confirmed_fragments(paragraphs, fragments):
    """人工确认片段命中检查（REQ-07）。

    入参：paragraphs 为解析输出段落（[{page, para, text}, ...]），
    fragments 为片段清单（[{id, column, expected_text, confirmed_by,
    confirmed_at}, ...]）。
    出参：{hits, misses, order_violations, pending, passed}。
    - 片段按规范化文本在指定页段落中检索完整命中；
    - 同栏片段首次命中位置必须随 id 顺序单调不减；
    - confirmed_by 为空的片段报告「待人工确认」（pending），不得计入
      通过依据；
    - passed = 已固化片段全命中且无顺序违例（pending 片段不影响
      passed，但必须在 pending 中如实呈现）。
    """
    normalized_pages = {}
    for paragraph in paragraphs or []:
        page = paragraph.get("page")
        text = paragraph.get("text") or ""
        if not text:
            continue
        normalized_pages.setdefault(page, []).append(
            (paragraph.get("para"), _norm_for_match(text))
        )
    hits = []
    misses = []
    pending = []
    last_position = {}
    order_violations = []
    for fragment in fragments or []:
        fid = fragment.get("id")
        expected = _norm_for_match(fragment.get("expected_text") or "")
        if expected.endswith("-"):
            expected = expected[:-1]
        page = fragment.get("page")
        column = fragment.get("column")
        position = None
        if page in normalized_pages and expected:
            for para_no, text in normalized_pages[page]:
                index = text.find(expected)
                if index >= 0:
                    position = (page, para_no, index)
                    break
        if not fragment.get("confirmed_by"):
            pending.append(
                {
                    "id": fid,
                    "reason": "待人工确认（confirmed_by 为空）",
                    "expected_text": (fragment.get("expected_text") or "")[:80],
                }
            )
            if position is None:
                misses.append(
                    {
                        "id": fid,
                        "reason": "未命中且待人工确认",
                        "expected_text": (fragment.get("expected_text") or "")[:80],
                    }
                )
            continue
        if position is None:
            misses.append(
                {
                    "id": fid,
                    "reason": "未在输出中找到完整片段",
                    "expected_text": (fragment.get("expected_text") or "")[:80],
                }
            )
            continue
        hits.append({"id": fid, "page": position[0], "para": position[1]})
        if column in ("left", "right"):
            previous = last_position.get(column)
            if previous is not None and position < previous:
                order_violations.append(
                    {
                        "id": fid,
                        "column": column,
                        "reason": "同栏片段首次命中位置先于前一片段（顺序颠倒）",
                    }
                )
            last_position[column] = position
    passed = bool(hits) and not misses and not order_violations
    return {
        "hits": hits,
        "misses": misses,
        "order_violations": order_violations,
        "pending": pending,
        "passed": passed,
    }


def check_forbidden_joins(paragraphs, pairs):
    """禁止跨栏连接检查（REQ-08）：命中数为 0 方为通过。

    入参：paragraphs 为解析输出段落，pairs 为连接对清单（[{id, page,
    tail, head, match_mode, note}, ...]）。
    匹配口径（大小写敏感）：
    - match_mode="glued"：仅检零间隔（tail + head 首尾相接）；
    - match_mode="any"：检零间隔或单空格。
    清单页码超出输出页范围记为数据错误（报告缺失，不抛异常）。
    """
    pages = {}
    for paragraph in paragraphs or []:
        text = paragraph.get("text") or ""
        if not text:
            continue
        pages.setdefault(paragraph.get("page"), []).append(
            (paragraph.get("para"), text)
        )
    hits = []
    data_errors = []
    for pair in pairs or []:
        pid = pair.get("id")
        page = pair.get("page")
        tail = pair.get("tail") or ""
        head = pair.get("head") or ""
        mode = pair.get("match_mode") or "any"
        if page not in pages:
            data_errors.append(
                {"pair_id": pid, "reason": "页码超出输出页范围: %s" % page}
            )
            continue
        forms = [tail + head]
        if mode == "any":
            forms.append(tail + " " + head)
        for para_no, text in pages[page]:
            for form in forms:
                index = text.find(form)
                while index >= 0:
                    hits.append(
                        {
                            "pair_id": pid,
                            "page": page,
                            "para": para_no,
                            "text": text[max(0, index - 30) : index + 60],
                        }
                    )
                    index = text.find(form, index + 1)
    return {
        "hits": hits,
        "data_errors": data_errors,
        "passed": not hits and not data_errors,
    }


_FIGURE_TABLE_RE = re.compile(
    r"^(Figure\s+\d+\.|Table\s+\d+\.|Fig\.\s+\d+\.)", re.IGNORECASE
)


def figure_table_pages(paragraphs):
    """图表/跨栏元素所在页识别（REQ-10）：返回题注所在页码集合。"""
    pages = set()
    for paragraph in paragraphs or []:
        text = (paragraph.get("text") or "").strip()
        if text and _FIGURE_TABLE_RE.match(text):
            pages.add(paragraph.get("page"))
    return pages