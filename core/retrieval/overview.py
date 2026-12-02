"""概览提问检索（r10 组4）：意图识别、区段定位、种子词。

纯函数模块（仅 import re），无 app 层依赖、零 IO 零网络——OV-1
离线可用的结构性保证。概览请求在 qa_service.ask 中被转换为对
论文结构性区段（摘要/引言/贡献/结论/front）的证据检索，不要求
用户问题原词出现在论文正文中（OV-2）；普通问题路径零改动。

常量集中定义（风格对齐 thresholds.py，单点可调）。
"""

import re

# 路径总开关（回滚用）：False 时调用侧短路、ask 完全回词面路径
OVERVIEW_ENABLED = True

# --- 意图模式表（OV-1：中英文概览表达；负例不命中即走词面路径）---
_OVERVIEW_PATTERNS_ZH = (
    "讲的什么",
    "讲什么",
    "讲了什么",
    "主要讲",
    "主要内容",
    "核心思想",
    "核心内容",
    "概括一下",
    "概括这篇",
 "总结一下",
    "介绍了什么",
    "说了什么",
)

_OVERVIEW_PATTERNS_EN = (
    "main idea",
    "main topic",
    "central idea",
    "key idea",
    "this paper about",
    "the paper about",
    "summary of this paper",
    "overview of this paper",
    "what is this paper",
    "what's this paper",
    "what does this paper",
)

# --- 区段标题词表（overview_candidates 归属判定）---
# zone: abstract / introduction / contribution / conclusion
_SECTION_TITLE_WORDS = {
    "abstract": ("abstract", "summary", "摘要"),
    "introduction": (
        "introduction",
        "motivation",
        "background",
        "our approach",
        "引言",
        "前言",
    ),
    "contribution": ("contribution", "贡献"),
    "conclusion": ("conclusion", "conclusions", "结语", "总结", "结论"),
}

# 排除态标题：其后段落一律不进候选（OV-3 参考文献红线）
_EXCLUDE_TITLE_WORDS = (
    "references",
    "bibliography",
    "reference",
    "参考文献",
    "致谢",
    "acknowledg",
    "附录",
    "appendix",
)

_TITLE_NOISE_RE = re.compile(r"^(?:[\d\s.]+|[ivxIVX]+[.)\s]+)")
_NUMBERED_HEADING_RE = re.compile(r"^\s*(?:\d+|[ivxIVX]+)[.)\s]+\S")
# 概览候选必须是完整句子（含终结符），纯标题/题名段一律剔除（OV-3）
_SENTENCE_END_RE = re.compile(r"[.。!?？]")

# --- 常量（单点可调）---
TITLE_MAX_CHARS = 60
OVERVIEW_MIN_QUOTE_CHARS = 40
FRONT_PARAGRAPH_LIMIT = 4

# 概览检索种子词（与问题词复合，处理概览+主题边界，spec 3.2.1）
OVERVIEW_SEED_TERMS = (
    # 英文论文写作框架词
    "paper",
    "propose",
    "present",
    "introduce",
    "study",
    "approach",
    "method",
    "result",
    "experiment",
    "contribution",
    "summary",
    "evaluate",
    "performance",
    "conclusion",
    # 中文框架词
    "本文",
    "提出",
    "方法",
    "实验",
    "结论",
)


def is_overview_question(question):
    """概览意图判定（纯本地规则，防御式：非 str 返回 False）。

    只判断「是否概览表达」；域外问题（预测股价等）不在此拦截——
    由既有提问域校验与无依据口径处理（OV-6）。
    """
    if not isinstance(question, str) or not question.strip():
        return False
    lowered = question.lower()
    for pattern in _OVERVIEW_PATTERNS_ZH:
        if pattern in question:
            return True
    for pattern in _OVERVIEW_PATTERNS_EN:
        if pattern in lowered:
            return True
    return False


def _normalized_title_text(text):
    stripped = _TITLE_NOISE_RE.sub("", str(text or "").strip().lower())
    return stripped


def _match_title_zone(normalized):
    """标题文本命中区段词表 → 返回 zone；排除词表 → 'excluded'；其他标题 → None。"""
    for zone, words in _SECTION_TITLE_WORDS.items():
        for word in words:
            if word in normalized:
                return zone
    for word in _EXCLUDE_TITLE_WORDS:
        if word in normalized:
            return "excluded"
    return "other"


def _is_title_like(paragraph):
    """标题判定：短段落 + 去编号归一后可匹配词表形态。"""
    text = str(paragraph.get("text") or "").strip()
    if not text or len(text) > TITLE_MAX_CHARS:
        return False
    normalized = _normalized_title_text(text)
    return _match_title_zone(normalized) != "other" or bool(normalized)


def overview_candidates(paragraphs):
    """概览候选段落定位（三段式：section_hint → 标题启发 → 排除态）。

    输入：解析层段落清单（[{page, para, text, section_hint?, ...}]）；
    输出：候选段落（原键 + _overview_zone 瞬态标注，仅存在于请求
    处理栈内，不入响应与存储）。

    规则：
    - 段落 section_hint 命中区段词 → 直接归属（前向兼容，当前恒空串）；
    - 短段落去编号归一后命中区段标题词表 → 判定为区段标题，其后正文
      归属该区段直至下一标题；命中排除词表（references/参考文献/致谢
      等）→ 进入排除态，其后段落全部不进候选（OV-3）；
    - 文档开头未遇区段标题前的段落归 front，限定前 FRONT_PARAGRAPH_LIMIT 段；
    - 候选池过滤：标题判定段自身、section_hint 为 title/heading、
      长度 < OVERVIEW_MIN_QUOTE_CHARS 的残片段。
    """
    output = []
    zone = "front"
    front_seen = 0
    for paragraph in paragraphs or []:
        text = str(paragraph.get("text") or "").strip()
        hint = str(paragraph.get("section_hint") or "").strip().lower()
        if hint in ("title", "heading"):
            zone = zone if zone != "front" else "front"
            continue
        if hint and _match_title_zone(hint) in ("abstract", "introduction", "contribution", "conclusion"):
            zone = _match_title_zone(hint)
            continue
        if len(text) <= TITLE_MAX_CHARS and text:
            normalized = _normalized_title_text(text)
            matched = _match_title_zone(normalized)
            if matched == "excluded":
                zone = "excluded"
                continue
            if matched in ("abstract", "introduction", "contribution", "conclusion"):
                zone = matched
                continue
            if _NUMBERED_HEADING_RE.match(text):
                # 其他章节标题（如 "3 Experiments"）：其后正文不属概览区段
                zone = "other"
                continue
            # 普通短句：不改变当前区段（长度不足会在池过滤剔除）
        if zone == "excluded":
            continue
        if zone == "front":
            if front_seen >= FRONT_PARAGRAPH_LIMIT:
                continue
            front_seen += 1
        if zone == "other":
            continue
        if len(text) < OVERVIEW_MIN_QUOTE_CHARS:
            continue
        if not _SENTENCE_END_RE.search(text):
            continue
        item = dict(paragraph)
        item["_overview_zone"] = zone
        output.append(item)
    return output