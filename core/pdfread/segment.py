"""行聚合与段落切分。

阶段 11（T165–T168）改造：行聚合从「全页同行直拼」改为
「先分栏 → 串栏行预拆分 → 栏内等价聚合 → 先左后右行流 → 跨栏 band 独立成段」；
行内拼接按横向间距恢复单词间距；行间拼接为三态断词合并。
`lines_to_paragraphs` 契约不变：签名仅追加带默认值的 page_width=None，
返回五字段结构 page/para/text/row_range/section_hint 不变。
"""

import re

from core.pdfread import layout as _layout

MAX_PARAGRAPH_CHARS = 2000

_LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}

_SENTENCE_END = re.compile(r"(?<=[。！？；.!?;])\s*")


def normalize_ligatures(text):
    for ligature, replacement in _LIGATURES.items():
        text = text.replace(ligature, replacement)
    return text


def join_hyphenation(text):
    return re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)


def split_long_paragraph(text):
    if len(text) <= MAX_PARAGRAPH_CHARS:
        return [text]
    pieces = []
    remaining = text
    while len(remaining) > MAX_PARAGRAPH_CHARS:
        window = remaining[:MAX_PARAGRAPH_CHARS]
        cut = max(window.rfind("。"), window.rfind("！"), window.rfind("？"), window.rfind("."))
        if cut < MAX_PARAGRAPH_CHARS // 2:
            cut = MAX_PARAGRAPH_CHARS - 1
        pieces.append(remaining[: cut + 1].strip())
        remaining = remaining[cut + 1 :].strip()
    if remaining:
        pieces.append(remaining)
    return [piece for piece in pieces if piece]


def _spans_to_text(spans):
    """行内拼接（T167）：按横向间距与双边界 ASCII alnum 条件恢复单词间距。

    中文相邻直拼（边界非 ASCII alnum 天然否决）；URL/DOI/复合词边界含
    非 alnum 字符同样否决，无需词表（5.1A.1-5 验收 3 例外清单）。
    """
    if not spans:
        return ""
    if not _layout.SPACE_RESTORE_ENABLED:
        return "".join(span.get("text", "") or "" for span in spans)
    parts = [spans[0].get("text", "") or ""]
    for index in range(1, len(spans)):
        previous = spans[index - 1]
        current = spans[index]
        previous_text = previous.get("text", "") or ""
        current_text = current.get("text", "") or ""
        if _needs_space(previous_text, current_text, previous, current):
            parts.append(" ")
        parts.append(current_text)
    return "".join(parts)


_ASCII_PUNCT_AFTER_SPACE = ",.;:!?"


def _needs_space(previous_text, current_text, previous, current):
    """行内插空格判定（T167 + T180 实测修正 + r8 组 5 三态）。

    双端 ASCII alnum 按间距判定（SPACE_GAP_RATIO，T180 校准 0.20→0.10：
    分档字符宽估算下 gap 普遍临界，0.20 漏插词间空格、0.10 实测五篇
    glued 45→7）；「标点续小写」特例：span 分片点落在逗号/句号等
    标点后（TJ kerning 常见形态，如 "demos," + "of"），次 span 以小写
    字母开头时按「gap ≥ 0」恢复标点后空格；「句号+大写」三态（r8）：
    次 span 以大写字母开头时按 gap 量级判定——gap > SPACE_GAP_MAX_RATIO×size
    视为跨栏/异常大间隙不插（保 two_columns.pdf 单栏回退路径直拼基线），
    否则插入空格恢复栏内句读空格（scenes. To / work. Our）。
    中文与 URL/复合词边界照旧否决。
    """
    tail = previous_text[-1:]
    head = current_text[:1]
    if not tail or not head:
        return False
    if tail.isspace() or head.isspace():
        return False
    if not (tail.isascii() and head.isascii()):
        return False
    tail_alnum = tail.isalnum()
    head_alnum = head.isalnum()
    punct_continuation = (
        tail in _ASCII_PUNCT_AFTER_SPACE and head_alnum and head.islower()
    )
    punct_upper = (
        tail in _ASCII_PUNCT_AFTER_SPACE
        and head.isalpha()
        and head.isupper()
    )
    if not ((tail_alnum and head_alnum) or punct_continuation or punct_upper):
        return False
    try:
        previous_size = float(previous.get("size", 12.0)) or 12.0
        current_size = float(current.get("size", 12.0)) or 12.0
    except (TypeError, ValueError):
        return False
    gap = float(current.get("x", 0.0)) - _layout.estimated_end(previous)
    if tail_alnum and head_alnum:
        if previous.get("width") is not None:
            # 精确宽度口径（r8 组 5 补充校准）：按字号是否变化细分——
            # 同字号词边界按 kerning 容差恢复空格（TJ kerning 词空隙可压缩
            # 至 0.5pt、可轻微重叠 -0.4pt，实测 Parallelized|collision 与
            # use|e_{i,a} 边界）；字号差 > 1.5 视为数学上下标边界，紧排
            # （e|i,a gap=0）不插、显著空隙（≥ SPACE_GAP_RATIO×size）才插。
            if abs(current_size - previous_size) > 1.5:
                return gap >= max(previous_size, current_size) * _layout.SPACE_GAP_RATIO
            return gap > -0.05 * max(previous_size, current_size)
        return gap >= max(previous_size, current_size) * _layout.SPACE_GAP_RATIO
    if punct_upper:
        if gap > _layout.SPACE_GAP_MAX_RATIO * max(previous_size, current_size):
            return False
        return True
    return gap >= -0.05 * max(previous_size, current_size)


def _hyphen_merge_ok(previous_text, current_text):
    """行级断词合并判定（T168，Q5 收紧式条件）。

    合并条件：行尾为 ASCII 小写字母 + 连字符、次行首为 ASCII 小写字母、
    行尾词内（去尾连字符）不含 / : = 数字与其他连字符、次行首词不含连字符。
    误合并实测出现时只允许收紧，不得放宽（spec 7.2-5）。
    """
    if not _layout.HYPHEN_MERGE_ENABLED:
        return False
    if not previous_text.endswith("-"):
        return False
    tail = previous_text[-2:-1]
    if not (tail.isascii() and tail.isalpha() and tail.islower()):
        return False
    head = current_text[:1]
    if not (head.isascii() and head.isalpha() and head.islower()):
        return False
    stripped = previous_text.rstrip()
    token = stripped.split()[-1] if stripped.split() else ""
    if not token or len(token) < 2:
        return False
    for char in token[:-1]:
        if char in _layout.HYPHEN_BLOCK_CHARS or char == "-":
            return False
    words = current_text.split()
    head_token = words[0] if words else ""
    if "-" in head_token:
        return False
    return True


def _group_rows(spans, page_width=None):
    """行流构造（T165 + r8 组 4）：双栏或嫌疑带软分栏时按栏组织，
    其余路径与旧行聚合逐行等价。

    行内拼接与串栏拆分共用 layout.estimated_end 双轨宽度估算
    （精确 /Widths 优先），版式判定剖面用 estimated_end_profile 估算口径。
    """
    if not spans:
        return []
    info = _layout.detect_layout(spans, page_width)
    if info["mode"] == _layout.TWO_COLUMN:
        return _two_column_rows(spans, info["gutter"])
    suspect = info.get("suspect_gutter")
    if (
        info["mode"] == _layout.UNDETERMINED
        and info.get("reason") == "cover"
        and suspect
    ):
        return _two_column_rows(spans, (float("-inf"), suspect[1]))
    return _single_column_rows(spans)


def _single_column_rows(spans):
    rows = _layout.group_rows_by_baseline(spans)
    for row in rows:
        row["text"] = _spans_to_text(row["spans"])
    return rows


def _row_copy(row, spans, band=False):
    size = float(spans[0].get("size", 12.0)) or 12.0
    return {
        "y": row["y"],
        "size": size,
        "spans": spans,
        "x": min(float(s.get("x", 0.0)) for s in spans),
        "end": max(_layout.estimated_end(s) for s in spans),
        "text": _spans_to_text(spans),
        "break_before": False,
        "break_after": bool(band),
        "band": bool(band),
    }


def _two_column_rows(spans, gutter):
    g1, g2 = gutter
    rows = _layout.group_rows_by_baseline(spans)
    left_rows = []
    right_rows = []
    band_rows = []
    for row in rows:
        if row["end"] <= g1:
            left_rows.append(_row_copy(row, row["spans"]))
            continue
        if row["x"] >= g2:
            right_rows.append(_row_copy(row, row["spans"]))
            continue
        if any(
            float(s.get("x", 0.0)) < g2 and _layout.estimated_end(s) > g2
            for s in row["spans"]
        ):
            band_rows.append(_row_copy(row, row["spans"], band=True))
            continue
        halves = _split_spanning_row(row, g2)
        if halves is None:
            band_rows.append(_row_copy(row, row["spans"], band=True))
            continue
        left_rows.append(_row_copy(row, halves[0]))
        right_rows.append(_row_copy(row, halves[1]))
    return _assemble_flow(left_rows, right_rows, band_rows)


def _split_spanning_row(row, g2):
    """混行拆分（r8 组 4 区域条件）：前缀未越过 g2 + 后缀起点在右栏。

    判定顺序（design 2.1.3A）：扫描相邻 span 边界，取满足
    prev_end ≤ g2 且 cur_x ≥ g2 且 cur_x − prev_end ≥ SPLIT_MIN_GAP_PT
    的边界为拆分点（多个候选取 cur_x 最小者，保证右半不吞左栏内容），
    返回 (left_spans, right_spans) 前缀/后缀二元组；无有效边界（灰区）
    返回 None，整行按跨栏块处理，禁止强行归单侧（spec 异常场景 3）。
    连续跨栏文本（行内存在估算右缘 > g2 的 span，如跨栏题注）由调用方
    先行判 band，不进入本函数。守恒约束：返回的 span 序列必须是行内
    span 的前缀/后缀切片，数量与文本逐字不变。
    """
    spans = row["spans"]
    split_index = None
    best_x = None
    for index in range(1, len(spans)):
        previous = spans[index - 1]
        current = spans[index]
        prev_end = _layout.estimated_end(previous)
        try:
            cur_x = float(current.get("x", 0.0))
        except (TypeError, ValueError):
            continue
        if (
            prev_end <= g2
            and cur_x >= g2
            and (cur_x - prev_end) >= _layout.SPLIT_MIN_GAP_PT
        ):
            if best_x is None or cur_x < best_x:
                best_x = cur_x
                split_index = index
    if split_index is None:
        return None
    return (spans[:split_index], spans[split_index:])


def _assemble_flow(left_rows, right_rows, band_rows):
    """最终行流（T166，Q2 band 切区段）：band → 区段左栏 → 区段右栏 → …。"""
    bands = sorted(band_rows, key=lambda row: -row["y"])
    flow = []
    remaining_left = sorted(left_rows, key=lambda row: -row["y"])
    remaining_right = sorted(right_rows, key=lambda row: -row["y"])
    for band in bands:
        seg_left, remaining_left = _take_above(remaining_left, band["y"])
        seg_right, remaining_right = _take_above(remaining_right, band["y"])
        _mark_switch(seg_left, seg_right)
        flow.extend(seg_left)
        flow.extend(seg_right)
        band["break_before"] = True
        band["break_after"] = True
        flow.append(band)
    _mark_switch(remaining_left, remaining_right)
    flow.extend(remaining_left)
    flow.extend(remaining_right)
    return flow


def _take_above(rows, boundary_y):
    index = 0
    while index < len(rows) and rows[index]["y"] > boundary_y:
        index += 1
    return rows[:index], rows[index:]


def _mark_switch(seg_left, seg_right):
    if seg_left and seg_right:
        seg_right[0]["break_before"] = True


def _join_rows(group):
    parts = []
    for index, row in enumerate(group):
        text = row["text"]
        if index > 0 and parts:
            previous = parts[-1]
            if previous.endswith("-") and _hyphen_merge_ok(previous, text):
                parts[-1] = previous[:-1]
                parts.append(text)
                continue
            tail = previous[-1:]
            head = text[:1]
            if tail.isascii() and tail.isalnum() and head.isascii() and head.isalnum():
                parts.append(" ")
            elif (
                tail in _ASCII_PUNCT_AFTER_SPACE
                and head.isascii()
                and head.isalnum()
                and head.islower()
            ):
                parts.append(" ")
        parts.append(text)
    return "".join(parts).strip()


def _is_ascii_letter(char):
    return bool(char) and char.isascii() and char.isalpha()


def _group_paragraphs(rows):
    groups = []
    current = []
    previous_y = None
    for row in rows:
        if not current:
            current = [row]
            previous_y = row["y"]
            continue
        if row.get("break_before") or current[-1].get("break_after"):
            groups.append(current)
            current = [row]
            previous_y = row["y"]
            continue
        gap = previous_y - row["y"]
        size = row["size"] or 12.0
        size_changed = abs(size - current[-1]["size"]) > 1.5
        if gap > size * 1.8 or size_changed:
            groups.append(current)
            current = [row]
        else:
            current.append(row)
        previous_y = row["y"]
    if current:
        groups.append(current)
    return groups


def lines_to_paragraphs(spans, page, page_width=None):
    rows = _group_rows(spans, page_width)
    if not rows:
        return [{"page": page, "para": 1, "text": "", "row_range": [0, 0], "section_hint": ""}]
    groups = _group_paragraphs(rows)
    output = []
    para_no = 1
    for group in groups:
        text = normalize_ligatures(_join_rows(group))
        text = join_hyphenation(text)
        if not text:
            continue
        for piece in split_long_paragraph(text):
            output.append(
                {
                    "page": page,
                    "para": para_no,
                    "text": piece,
                    "row_range": [0, len(group) - 1],
                    "section_hint": "",
                }
            )
            para_no += 1
    if not output:
        output.append({"page": page, "para": 1, "text": "", "row_range": [0, 0], "section_hint": ""})
    return output