"""双栏版式判定纯函数：常量、三级回滚开关、投影剖面与双峰验证。

设计依据 design 2.9.2（T162–T164）：
- 11 项可调常量对齐 2.9.0.2 表，对应 spec 7.2-4/7.2-5 校准定位；
- 三级开关（版式/间距/断词）为模块级常量，全关时输出与修复前逐字等价；
- estimated_end 是全部横向覆盖判定的单一估算来源，只用于判定、不进入输出文本；
- 本模块为纯函数集合：无 IO、无状态、不依赖 segment（避免循环导入）。
"""

import math
import time

# --- 三级回滚开关（Q6：模块常量，非用户配置） ---
LAYOUT_DETECT_ENABLED = True
SPACE_RESTORE_ENABLED = True
HYPHEN_MERGE_ENABLED = True

# --- 11 项可调常量（design 2.9.0.2 初值，spec 7.2-4/7.2-5 实测校准） ---
# 校准记录（T180 五篇真实 PDF 68 页实测，2026-11-26）：
# - CHAR_WIDTH_FACTOR 0.50 → 0.40：0.50 对 Times 系正文字体高估 span 宽度，
#   27% 行内相邻 span 估算重叠（最大 50pt），左栏估算右缘越过真实栏间隙
#   污染覆盖带；0.40 保守低估，间隙带还原真实（Holodeck p3 间隙 [285,307)）。
# - GUTTER_COVER_TOLERANCE 0.10 → 0.35：真实页含页眉/页脚/跨栏题注/图表，
#   间隙带被 10%-35% 行交叉覆盖属常态（19 行页 2 行污染即否决）；0.35 实测
#   双栏命中 15 页（0.10 仅 7 页），误判防护由 G5 行首双峰分位验证承担。
GUTTER_MIN_ABS_PT = 18.0
GUTTER_MIN_WIDTH_RATIO = 0.03
GUTTER_COVER_TOLERANCE = 0.35
COLUMN_BALANCE_MIN = 0.20
GUTTER_CENTER_WINDOW = (0.25, 0.75)
CLUSTER_SEPARATION_MIN = 1.0
SPAN_GAP_COVER_RATIO = 0.60
CHAR_WIDTH_FACTOR = 0.40
SPACE_GAP_RATIO = 0.10
MIN_LAYOUT_ROWS = 6
LAYOUT_SOFT_BUDGET_MS = 200.0

# --- r8 新增常量（sage_p8_column_fix，2026-12-02） ---
# SPLIT_MIN_GAP_PT：混行拆分的最小行内空隙（pt）。取值依据：SAGE 栏内
# 相邻 span 真实空隙 ≥ 2.4pt，跨栏混行拆分点空隙实测 15~27pt，2.0pt 下限
# 只拦截重叠/负间隙形态，防止同栏相邻 span 被误拆（组 4 区域条件配套）。
SPLIT_MIN_GAP_PT = 2.0
# SPACE_GAP_MAX_RATIO：句号+大写恢复空格的 gap 量级上限（×字号）。
# 取值依据：SAGE 栏内句读空隙实测 5.42~7.09pt（≤1.0×size≈10pt），
# two_columns.pdf 单栏回退路径跨栏 gap 实测 36.4~89.7pt（>1.0×size），
# 以 1.0×size 为分隔带使跨栏拼接保持直拼、栏内句读恢复空格（组 5 配套）。
SPACE_GAP_MAX_RATIO = 1.0

# 断词合并收紧字符集（Q5：行尾词内含任一字符则不合并，只允许收紧）
HYPHEN_BLOCK_CHARS = "/:=0123456789"

# 投影剖面垂直带宽度（2pt）
BAND_WIDTH_PT = 2.0
# 疑似间隙覆盖率上限：介于空白容差与该值的带视为「有间隙嫌疑但被串行污染」（G2）
SUSPECT_COVER_RATIO = 0.50

SINGLE = "single"
TWO_COLUMN = "two_column"
UNDETERMINED = "undetermined"

_monotonic = time.perf_counter


class _BudgetExceeded(Exception):
    pass


def gutter_min_pt(page_width):
    try:
        width = float(page_width or 0.0)
    except (TypeError, ValueError):
        width = 0.0
    return max(GUTTER_MIN_ABS_PT, GUTTER_MIN_WIDTH_RATIO * width)


# 字符分档宽度表（Times/Helvetica 度量近似，单位 em；T180 实测修正）。
# 「字符数 × 系数」方案被五篇实测证伪：词间空格信号（~0.25em）与字符
# 宽度方差同量级，任何固定系数都无法支撑行内空格判定（'fulfills' 全窄
# 字符 ~0.34em/char，'physical' 混合 ~0.41em/char，同一文档差异 20%）。
# 分档近似对英文词宽误差 ~±5-10%（'Rule' 实测 12.9pt vs 估算 13.2pt）。
_NARROW_CHARS = set("ijlt.,;:!|'`()[]{}frI-\\\"*")
_WIDE_CHARS = set("mwMW@")
_NARROW_WIDTH = 0.30
_WIDE_WIDTH = 0.72
_DIGIT_WIDTH = 0.55
_UPPER_WIDTH = 0.65
_DEFAULT_WIDTH = 0.45
_SPACE_WIDTH = 0.27
_CJK_WIDTH = 1.0


def estimate_text_width(text, size):
    """按字符分档估算文本渲染宽度（em 累加 × 字号）。"""
    em = 0.0
    for char in text:
        if char == " ":
            em += _SPACE_WIDTH
        elif char.isdigit():
            em += _DIGIT_WIDTH
        elif char in _NARROW_CHARS:
            em += _NARROW_WIDTH
        elif char in _WIDE_CHARS:
            em += _WIDE_WIDTH
        elif "\u4e00" <= char <= "\u9fff" or "\u3000" <= char <= "\u303f":
            em += _CJK_WIDTH
        elif char.isupper():
            em += _UPPER_WIDTH
        else:
            em += _DEFAULT_WIDTH
    return em * float(size or 12.0)


def estimated_end(span):
    """span 右缘估算：精确 /Widths 优先，缺失时回退分档字符宽（r8 双轨）。

    单一来源、只用于横向几何判定（拆分/空格恢复）、不进入输出文本。
    """
    text = span.get("text") or ""
    try:
        x = float(span.get("x", 0.0))
        size = float(span.get("size", 12.0)) or 12.0
    except (TypeError, ValueError):
        return 0.0
    if not text:
        return x
    exact = span.get("width")
    if exact is not None:
        try:
            exact_value = float(exact)
        except (TypeError, ValueError):
            exact_value = None
        if exact_value is not None and math.isfinite(exact_value) and exact_value > 0:
            return x + exact_value
    return x + estimate_text_width(text, size)


def estimated_end_profile(span):
    """剖面判定专用右缘估算（r8 组 4）：忽略精确 width，只用分档估算。

    版式判定（候选带扫描、行几何）必须与引入精确宽度前的口径逐字一致，
    否则空白带边界跳变导致 gutter 候选带漂移（SAGE p8 实测
    [268.14, 316.14] → [268.14, 292.14]），判定分布与拆分几何连锁失效。
    """
    text = span.get("text") or ""
    try:
        x = float(span.get("x", 0.0))
        size = float(span.get("size", 12.0)) or 12.0
    except (TypeError, ValueError):
        return 0.0
    if not text:
        return x
    return x + estimate_text_width(text, size)


def _check_finite(spans):
    for span in spans:
        for key in ("x", "y", "size"):
            try:
                value = float(span.get(key, 0.0))
            except (TypeError, ValueError):
                raise ValueError("non-numeric " + key)
            if not math.isfinite(value):
                raise ValueError("non-finite " + key)


def group_rows_by_baseline(spans):
    """与既有 _group_rows 相同的基线容差聚合并补充行几何信息。

    容差公式（abs(y 差) <= max(2.0, size*0.5)）原样保留，只是输出额外带
    x（行首起点）与 end（行最大估算右缘）供版式判定与串栏拆分使用。
    """
    if not spans:
        return []
    ordered = sorted(
        spans,
        key=lambda s: (-round(float(s.get("y", 0.0)), 1), float(s.get("x", 0.0))),
    )
    rows = []
    for span in ordered:
        y = float(span.get("y", 0.0))
        size = float(span.get("size", 12.0)) or 12.0
        if rows and abs(rows[-1]["y"] - y) <= max(2.0, size * 0.5):
            rows[-1]["spans"].append(span)
        else:
            rows.append({"y": y, "size": size, "spans": [span]})
    for row in rows:
        row["spans"].sort(key=lambda s: float(s.get("x", 0.0)))
        row["x"] = float(row["spans"][0].get("x", 0.0))
        row["end"] = max(estimated_end_profile(s) for s in row["spans"])
    return rows


def _check_budget(started):
    if _monotonic() - started > LAYOUT_SOFT_BUDGET_MS / 1000.0:
        raise _BudgetExceeded()


def _scan_gutter(rows, page_width, started):
    """投影剖面扫描（G1/G2/G4）：返回 (候选间隙或 None, 疑似原因或 None, 嫌疑带区间或 None)。

    行覆盖取行内各 span 覆盖带的并集：同一纵向行的左右栏 span 之间的
    空隙不会被行级区间填平，串栏 span（横跨间隙）才计入覆盖。
    r8 组 3：suspect 命中时一并返回嫌疑带区间（不再丢弃坐标）。
    """
    if not rows:
        return None, None, None
    left = min(row["x"] for row in rows)
    right = max(row["end"] for row in rows)
    min_width = gutter_min_pt(page_width)
    if right - left < 2 * min_width:
        return None, None, None
    count = int((right - left) / BAND_WIDTH_PT) + 1
    covered = [0] * count
    total = len(rows)
    for row in rows:
        bands = set()
        for span in row["spans"]:
            try:
                x = float(span.get("x", 0.0))
            except (TypeError, ValueError):
                continue
            start_index = max(0, int((x - left) / BAND_WIDTH_PT))
            end_index = min(count, int((estimated_end_profile(span) - left) / BAND_WIDTH_PT) + 1)
            for index in range(start_index, end_index):
                bands.add(index)
        for index in bands:
            covered[index] += 1
    _check_budget(started)
    blank_limit = GUTTER_COVER_TOLERANCE * total
    suspect_limit = SUSPECT_COVER_RATIO * total
    center_low = left + GUTTER_CENTER_WINDOW[0] * (right - left)
    center_high = left + GUTTER_CENTER_WINDOW[1] * (right - left)
    mid = (left + right) / 2.0

    def _zones(limit):
        zones = []
        index = 0
        while index < count:
            if covered[index] > limit:
                index += 1
                continue
            end = index
            while end < count and covered[end] <= limit:
                end += 1
            zones.append((index, end))
            index = end
        return zones

    def _accept(index, end):
        x1 = left + index * BAND_WIDTH_PT
        x2 = left + end * BAND_WIDTH_PT
        center = (x1 + x2) / 2.0
        if not (center_low <= center <= center_high and (x2 - x1) >= min_width):
            return None
        return (x2 - x1, [x1, x2], center)

    best = None
    for index, end in _zones(blank_limit):
        candidate = _accept(index, end)
        if candidate is None:
            continue
        width = candidate[0]
        center = candidate[2]
        if (
            best is None
            or width > best[0] + 1e-9
            or (abs(width - best[0]) <= 1e-9 and abs(center - mid) < abs(best[2] - mid))
        ):
            best = candidate
    if best is not None:
        return best[1], None, None
    for index, end in _zones(suspect_limit):
        candidate = _accept(index, end)
        if candidate is not None:
            return None, "cover", candidate[1]
    return None, None, None


def _percentile(values, ratio):
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(round(ratio * (len(ordered) - 1)))))
    return float(ordered[index])


def _verify_bimodal(rows, gutter):
    """阶段二验证（G3/G5）：行首起点双峰分离与栏行数均衡。

    双峰样本取「行首」（T163 口径）：左簇 = 以左栏文本开始的行的行首
    x（行首 < g1，聚在左栏左缘）；右簇 = 各行内第一个起点不早于 g2 的
    span 起点（右半行行首，聚在右栏左缘——覆盖左右栏同基线的网格排版，
    此类页面不存在整行以右栏开始的行）。跨栏行中部 span 会混入右簇尾
    部，簇统计用 P5–P95 分位数稳健化吸收。栏行数按 y 基线去重。
    """
    g1, g2 = gutter
    left_x = []
    right_x = []
    left_rows = set()
    right_rows = set()
    for row in rows:
        spans = row["spans"]
        if not spans:
            continue
        try:
            head = float(spans[0].get("x", 0.0))
            y = round(float(spans[0].get("y", 0.0)), 1)
        except (TypeError, ValueError):
            continue
        if head < g1:
            left_x.append(head)
            left_rows.add(y)
        for span in spans:
            try:
                x = float(span.get("x", 0.0))
            except (TypeError, ValueError):
                continue
            if x >= g2 - 1.0:
                right_x.append(x)
                try:
                    right_rows.add(round(float(span.get("y", 0.0)), 1))
                except (TypeError, ValueError):
                    pass
                break
    if not left_x or not right_x:
        return "no_columns"
    non_spanning = len(left_rows) + len(right_rows)
    if min(len(left_rows), len(right_rows)) < COLUMN_BALANCE_MIN * non_spanning:
        return "balance"
    separation = _percentile(right_x, 0.10) - _percentile(left_x, 0.90)
    spread = max(
        _percentile(left_x, 0.95) - _percentile(left_x, 0.05),
        _percentile(right_x, 0.95) - _percentile(right_x, 0.05),
        1.0,
    )
    if separation < CLUSTER_SEPARATION_MIN * spread:
        return "separation"
    return "ok"


def detect_layout(spans, page_width=None):
    """版式判定入口（纯函数）。

    返回 {"mode": single|two_column|undetermined, "gutter": [x1,x2]|None,
    "reason": str, "rows": n}。判定不成立一律回退单栏（undetermined），
    不抛异常、不中断解析（G7）。
    """
    info = {"mode": UNDETERMINED, "gutter": None, "reason": "", "rows": 0}
    if not LAYOUT_DETECT_ENABLED:
        info["mode"] = SINGLE
        info["reason"] = "disabled"
        return info
    started = _monotonic()
    try:
        _check_finite(spans or [])
        rows = group_rows_by_baseline(spans or [])
        info["rows"] = len(rows)
        if len(rows) < MIN_LAYOUT_ROWS:
            info["reason"] = "too_few_rows"
            return info
        gutter, suspect, suspect_zone = _scan_gutter(rows, page_width, started)
        if gutter is None:
            if suspect:
                info["reason"] = suspect
                if suspect == "cover" and suspect_zone:
                    info["suspect_gutter"] = suspect_zone
                return info
            info["mode"] = SINGLE
            info["reason"] = "no_gutter"
            return info
        verdict = _verify_bimodal(rows, gutter)
        if verdict != "ok":
            info["reason"] = verdict
            return info
        info["mode"] = TWO_COLUMN
        info["gutter"] = gutter
        info["reason"] = "ok"
        return info
    except _BudgetExceeded:
        info["reason"] = "layout_budget"
        return info
    except Exception as exc:  # noqa: BLE001  G7：任何异常回退单栏，不中断解析
        info["reason"] = "layout_error:" + type(exc).__name__
        return info