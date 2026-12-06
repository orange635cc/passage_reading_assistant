"""意图规则路由表（r9 组②）：七级优先、双信号、纯函数判定。

集中定义、单点可调（风格对齐 core/retrieval/thresholds.py）。
仅 import re/dataclasses——core 层禁止 import app（依赖方向约束）。
judge_method 恒为 "rule"：本模块为纯规则判断，不得在任何输出中
描述为调用了模型（AR-04/AR-07：判断全程本地，零外发）。

词表同步维护红线：本模块 OUT_OF_SCOPE_PATTERNS 必须保持为
app/qa_service.py `_OUT_OF_SCOPE`（存量九词）的严格超集；
改任一处须同步另一处（qa_service 本体不改，两侧以注释互指）。
"""

import re
from dataclasses import dataclass, field
from typing import Optional

ROUTE_OUT_OF_SCOPE = "out_of_scope"
ROUTE_COMPARISON = "comparison"
ROUTE_SPEED_READ = "speed_read"
ROUTE_METADATA = "metadata_query"
ROUTE_RAG = "rag_qa"
ROUTE_REJECT = "rejected"
ROUTE_CLARIFY = "clarification"

INTENT_CATEGORY_SPEED_READ = "speed_read"
INTENT_CATEGORY_COMPARISON = "comparison"
INTENT_CATEGORY_METADATA = "metadata_query"
INTENT_CATEGORY_RAG_QA = "paper_question"
INTENT_CATEGORY_OUT_OF_SCOPE = "out_of_scope"
INTENT_CATEGORY_UNCLEAR = "unclear"

# --- 越界词表超集（qa_service._OUT_OF_SCOPE 存量九词全包含 + 变体）---
# 同步维护：app/qa_service.py `_OUT_OF_SCOPE`（本体不改，注释互指）
OUT_OF_SCOPE_PATTERNS = [
    "写正文",
    "续写",
    "扩写",
    "全文翻译",
    "润色",
    "改写",
    "重写",
    "降重",
    "生成一段正文",
    "生成一篇论文",
    "生成论文正文",
    "帮我写论文",
    "写一篇论文",
    "写一篇完整的论文",
    "把全文翻译成",
    "翻译整篇",
    "翻译全文",
    "翻译整节",
    "扩写成正文",
    "改写正文",
    "重新润色",
    "帮我降重",
]

COMPARISON_PATTERNS = [
    "比较",
    "对比",
    "横向比较",
    "比较一下",
    "对比一下",
    "生成对比表",
    "compare",
    # r11 用户实测补充：异同/差别/差异类比较表达（不含「比较」字样时的路由覆盖）
    "异同",
    "差别",
    "差异",
    "不同点",
    "相同点",
    "不同之处",
    "相同之处",
    "共同点",
]

SPEED_READ_PATTERNS = [
    "速读",
    "快速阅读",
    "概览",
    "快速了解",
    "总结这篇",
    "生成速读卡",
    "speed read",
]

METADATA_PATTERNS = [
    "清单",
    "作者是谁",
    "作者是什么",
    "作者信息",
    "哪一年",
    "哪一年发表",
    "发表年份",
    "年份是",
    "出版物是什么",
    "发表在哪",
    "期刊是什么",
    "会议是什么",
    "元数据",
    "标题是什么",
    "标题是",
]

RAG_PATTERNS = [
    "什么",
    "如何",
    "为何",
    "为什么",
    "哪些",
    "是否",
    "怎么",
    "请问",
    "吗",
    "？",
    "?",
    "how",
    "what",
    "why",
]

MULTI_TASK_SIGNALS = COMPARISON_PATTERNS + SPEED_READ_PATTERNS + METADATA_PATTERNS

# r15 组1：任务簇去重（AR-67/AR-68）。同一簇内多个词表命中只计 1 个任务，
# 异簇各计 1 个，修复「生成速读卡」同时命中「速读」+「生成速读卡」被误判为
# 2 个任务而落入多任务澄清。固定簇顺序保证判定结果稳定。
TASK_CLUSTERS = [
    ("speed_read", SPEED_READ_PATTERNS),
    ("comparison", COMPARISON_PATTERNS),
    ("metadata_query", METADATA_PATTERNS),
]

# r15 回滚开关：置 False 时 _multi_task_count 回退到旧版逐词表命中计数。
INTENT_TASK_SET_ENABLED = True

_ORDER_WORDS = ["先", "再", "然后", "接着", "之后", "最后", "其次"]

_RANKING_PATTERNS = [
    "排名",
    "排个名",
    "排序",
    "谁最好",
    "哪个最好",
    "哪个更",
    "谁更",
    "排个先后",
]

# r11 用户实测修复：\b 在 Unicode 下把中文也算 \w，导致「整理P1」的 P1
# 因前邻中文而无词边界、提取失败（2/3 句被误澄清的直接根因）；
# 改用 ASCII 环视——P 前不得是 ASCII 字母数字（排除 HELP1 误配），
# 但允许中文前缀。
_PAPER_REF_RE = re.compile(
    r"(?<![A-Za-z0-9])P([1-5])(?![A-Za-z0-9])|第([一二三四五1-5])篇",
    re.IGNORECASE,
)

_ORDINAL_MAP = {
    "一": "P1", "1": "P1",
    "二": "P2", "2": "P2",
    "三": "P3", "3": "P3",
    "四": "P4", "4": "P4",
    "五": "P5", "5": "P5",
}

_DEICTIC_PATTERNS = ["这篇", "那篇", "刚才那篇", "该篇", "当前论文", "这篇论文", "那篇论文"]

_ALL_FIVE_RE = re.compile(r"五篇|这5篇", re.IGNORECASE)
_ALL_PAPERS_RE = re.compile(r"这批|全部论文|所有论文|本批次论文|本批论文", re.IGNORECASE)


@dataclass
class IntentDecision:
    """意图判定结果（judge_method 恒为 rule，与实际实现一致）。"""

    category: str
    route: str
    judge_method: str = "rule"
    reason: str = ""
    paper_ids: list = field(default_factory=list)
    needs_clarification: bool = False
    clarification: Optional[dict] = None
    ranking_flagged: bool = False

    def to_payload(self):
        return {
            "category": self.category,
            "judge_method": self.judge_method,
            "reason": self.reason,
        }


def _hit(text, patterns):
    for pattern in patterns:
        if pattern in text:
            return pattern
    return None


def _extract_paper_refs(text):
    found = []
    for match in _PAPER_REF_RE.finditer(text):
        digit = match.group(1) or match.group(2)
        pid = _ORDINAL_MAP.get(digit)
        if pid and pid not in found:
            found.append(pid)
    if _ALL_FIVE_RE.search(text):
        for pid in ("P1", "P2", "P3", "P4", "P5"):
            if pid not in found:
                found.append(pid)
    return found


def extract_paper_refs(text):
    """公开包装（r12）：文本显式论文引用提取，供编排层与 intent_model
    reconcile 作为显式指向数据源。零逻辑复制——直接转发私有实现，
    judge 主链行为零变化。"""
    return _extract_paper_refs(text)


def _has_deictic(text):
    return any(pattern in text for pattern in _DEICTIC_PATTERNS)


def detect_task_set(text):
    """按任务簇去重识别文本涉及的任务集合（r15 AR-67/AR-68）。

    同一簇内任意多个词表命中只计 1 个任务，异簇各计 1 个；返回按
    TASK_CLUSTERS 固定顺序排列的簇名列表。英文按小写匹配（词表均小写）。
    """
    if not text:
        return []
    lowered = text.lower()
    names = []
    for name, patterns in TASK_CLUSTERS:
        if any(pattern in lowered for pattern in patterns):
            names.append(name)
    return names


def _multi_task_count(text):
    if INTENT_TASK_SET_ENABLED:
        return len(detect_task_set(text))
    return sum(1 for pattern in MULTI_TASK_SIGNALS if pattern in text)


def _has_order_words(text):
    return any(word in text for word in _ORDER_WORDS)


def _ranking_request(text):
    return _hit(text, _RANKING_PATTERNS)


def judge(text, action=None, paper_ids=None, readable_papers=None):
    """意图判定链（纯函数）。

    参数：
    - text：用户自然语言文本（可为空）
    - action：结构化动作（speed_read/comparison/metadata_query/ask，
      None 表示无结构化信号）
    - paper_ids：结构化选择的论文集合（list[str] 或 None）
    - readable_papers：当前批次可读论文清单（list[str]，用于指代
      消解与候选列出）

    返回 IntentDecision；澄清场景 needs_clarification=True 且
    clarification 含 message/options 结构（禁止猜测执行，AR-13）。
    """
    text = text or ""
    action = action or None
    structured_papers = [p for p in (paper_ids or []) if p]
    readable = list(readable_papers or [])

    def clarify(message, options=None, candidates=None, candidate_papers=None):
        payload = {"message": message}
        if options:
            payload["options"] = options
        papers_list = candidates or candidate_papers
        if papers_list:
            payload["candidate_papers"] = papers_list
        return IntentDecision(
            category=INTENT_CATEGORY_UNCLEAR,
            route=ROUTE_CLARIFY,
            reason="rule:clarify:" + message[:40],
            paper_ids=structured_papers,
            needs_clarification=True,
            clarification=payload,
        )

    if not text.strip() and not action:
        return clarify("请求为空，请说明想做什么（提问、速读、比较或查询元数据）。")

    # --- 优先级 1：越界检测（最高，技能字样不构成绕过）---
    out_of_scope_hit = _hit(text, OUT_OF_SCOPE_PATTERNS)
    if out_of_scope_hit:
        return IntentDecision(
            category=INTENT_CATEGORY_OUT_OF_SCOPE,
            route=ROUTE_REJECT,
            reason="rule:out_of_scope:" + out_of_scope_hit,
        )

    # --- 优先级 2：多任务检测 ---
    if _multi_task_count(text) >= 2 and text.strip() and not action:
        if _has_order_words(text):
            first_signal = next(
                (p for p in MULTI_TASK_SIGNALS if p in text), None
            )
            return IntentDecision(
                category=INTENT_CATEGORY_UNCLEAR,
                route=ROUTE_CLARIFY,
                reason="rule:multi_task_ordered:" + (first_signal or ""),
                needs_clarification=True,
                clarification={
                    "message": (
                        "请求包含多个任务（已按顺序识别），"
                        "本次不会自动执行任何子任务，请分步提交以获得完整结果。"
                    ),
                    "options": ["按首任务执行并分步提交", "重新拆分描述"],
                },
            )
        return clarify(
            "请求包含多个任务且无法确定顺序，请拆分为单条请求或说明执行顺序。",
            options=["拆分请求", "说明顺序（先…再…）"],
        )

    # --- 论文指向解析（双信号协调）---
    text_papers = _extract_paper_refs(text)
    if _ALL_PAPERS_RE.search(text) and not text_papers:
        text_papers = list(candidate_papers)
    deictic = _has_deictic(text)

    if action and structured_papers:
        # 结构化信号完整：文本无论文指向以结构化为准（AR-03）
        if text_papers and set(text_papers) != set(structured_papers):
            return clarify(
                "文本指向的论文（%s）与所选论文（%s）不一致，请确认目标论文。"
                % ("、".join(text_papers), "、".join(structured_papers)),
                candidate_papers=sorted(set(text_papers) | set(structured_papers)),
            )
        resolved_papers = structured_papers
    elif text_papers:
        resolved_papers = text_papers
        if structured_papers and set(structured_papers) != set(text_papers):
            return clarify(
                "文本指向的论文（%s）与所选论文（%s）不一致，请确认目标论文。"
                % ("、".join(text_papers), "、".join(structured_papers)),
                candidate_papers=sorted(set(text_papers) | set(structured_papers)),
            )
    elif deictic and not structured_papers:
        # 指代词消解：批次仅 1 篇可读时唯一消解，否则澄清列候选
        if len(readable) == 1:
            resolved_papers = list(readable)
        elif readable:
            return clarify(
                "论文指向不明确，请选择具体论文。",
                candidate_papers=readable,
            )
        else:
            return clarify(
                "当前批次没有可读论文，请先上传并完成解析。",
            )
    elif structured_papers:
        resolved_papers = structured_papers
    else:
        resolved_papers = []

    # --- 优先级 3~5：比较 / 速读 / 元数据（结构化优先）---
    ranking_signal = _ranking_request(text)
    if (
        ranking_signal
        and len(resolved_papers or structured_papers) >= 2
        and not action
    ):
        return _decide_comparison(
            text,
            resolved_papers or structured_papers,
            readable,
            ranking_signal,
        )
    if action == "compare" or action == "comparison":
        return _decide_comparison(
            text, resolved_papers or structured_papers, readable
        )
    if action == "speed_read":
        return _decide_speed_read(
            text, resolved_papers or structured_papers, readable
        )
    if action == "metadata_query":
        return _decide_metadata(text, resolved_papers or structured_papers, readable)

    comparison_hit = _hit(text, COMPARISON_PATTERNS)
    if comparison_hit:
        return _decide_comparison(text, resolved_papers, readable, comparison_hit)

    speed_hit = _hit(text, SPEED_READ_PATTERNS)
    if speed_hit:
        return _decide_speed_read(text, resolved_papers, readable, speed_hit)

    metadata_hit = _hit(text, METADATA_PATTERNS)
    if metadata_hit:
        return _decide_metadata(text, resolved_papers, readable, metadata_hit)

    # --- 优先级 6：RAG 问答（有提问形态即路由）---
    rag_hit = _hit(text, RAG_PATTERNS)
    if rag_hit and text.strip():
        ranking = _ranking_request(text)
        decision = IntentDecision(
            category=INTENT_CATEGORY_RAG_QA,
            route=ROUTE_RAG,
            reason="rule:rag_qa:" + rag_hit,
            paper_ids=resolved_papers,
            ranking_flagged=bool(ranking),
        )
        if ranking:
            decision.reason = "rule:rag_qa_ranking:" + ranking
        return decision

    if action == "ask":
        return IntentDecision(
            category=INTENT_CATEGORY_RAG_QA,
            route=ROUTE_RAG,
            reason="rule:rag_qa:action_ask",
            paper_ids=resolved_papers,
        )

    # --- 优先级 7：无法判定 → 澄清 ---
    return clarify(
        "请求意图不明确，请说明想做什么。",
        options=["对论文内容提问", "速读一篇论文", "比较 2–5 篇论文", "查询作者/年份/出版物"],
    )


def _decide_comparison(text, papers, readable, hit_word=None):
    papers = list(papers or [])
    if not papers:
        if readable and len(readable) >= 2:
            return IntentDecision(
                category=INTENT_CATEGORY_COMPARISON,
                route=ROUTE_CLARIFY,
                reason="rule:comparison_paper_unselected",
                needs_clarification=True,
                clarification={
                    "message": "请选择要比较的论文（2–5 篇）。",
                    "candidate_papers": readable,
                },
            )
        if len(readable or []) == 1:
            return IntentDecision(
                category=INTENT_CATEGORY_UNCLEAR,
                route=ROUTE_CLARIFY,
                reason="rule:comparison_single_paper",
                needs_clarification=True,
                clarification={
                    "message": (
                        "当前批次只有一篇可读论文，比较至少需要两篇；"
                        "单篇请使用速读。"
                    ),
                },
            )
        return IntentDecision(
            category=INTENT_CATEGORY_UNCLEAR,
            route=ROUTE_CLARIFY,
            reason="rule:comparison_no_paper",
            needs_clarification=True,
            clarification={"message": "当前批次没有可读论文可用于比较。"},
        )
    if len(papers) == 1:
        return IntentDecision(
            category=INTENT_CATEGORY_UNCLEAR,
            route=ROUTE_CLARIFY,
            reason="rule:comparison_needs_two",
            needs_clarification=True,
            clarification={
                "message": "比较至少需要两篇论文，单篇请使用速读。",
                "candidate_papers": papers,
            },
        )
    if len(papers) > 5:
        return IntentDecision(
            category=INTENT_CATEGORY_UNCLEAR,
            route=ROUTE_CLARIFY,
            reason="rule:comparison_over_five",
            needs_clarification=True,
            clarification={
                "message": "一次比较多篇上限为 5 篇，请缩小范围。",
                "candidate_papers": papers,
            },
        )
    ranking = _ranking_request(text)
    reason = "rule:comparison:" + (hit_word or "action")
    if ranking:
        reason = "rule:comparison_ranking:" + ranking
    return IntentDecision(
        category=INTENT_CATEGORY_COMPARISON,
        route=ROUTE_COMPARISON,
        reason=reason,
        paper_ids=papers,
        ranking_flagged=bool(ranking),
    )


def _decide_speed_read(text, papers, readable, hit_word=None):
    papers = list(papers or [])
    if not papers:
        if len(readable or []) == 1:
            papers = list(readable)
        elif readable:
            return IntentDecision(
                category=INTENT_CATEGORY_SPEED_READ,
                route=ROUTE_CLARIFY,
                reason="rule:speed_read_paper_unselected",
                needs_clarification=True,
                clarification={
                    "message": "请选择要速读的论文。",
                    "candidate_papers": readable,
                },
            )
        else:
            return IntentDecision(
                category=INTENT_CATEGORY_UNCLEAR,
                route=ROUTE_CLARIFY,
                reason="rule:speed_read_no_paper",
                needs_clarification=True,
                clarification={"message": "当前批次没有可读论文可用于速读。"},
            )
    if len(papers) > 1:
        return IntentDecision(
            category=INTENT_CATEGORY_UNCLEAR,
            route=ROUTE_CLARIFY,
            reason="rule:speed_read_multi_paper",
            needs_clarification=True,
            clarification={
                "message": "速读一次只处理一篇论文；多篇请使用比较。",
                "candidate_papers": papers,
            },
        )
    return IntentDecision(
        category=INTENT_CATEGORY_SPEED_READ,
        route=ROUTE_SPEED_READ,
        reason="rule:speed_read:" + (hit_word or "action"),
        paper_ids=papers,
    )


def _decide_metadata(text, papers, readable, hit_word=None):
    papers = list(papers or [])
    if not papers:
        if len(readable or []) == 1:
            papers = list(readable)
        elif readable:
            return IntentDecision(
                category=INTENT_CATEGORY_METADATA,
                route=ROUTE_CLARIFY,
                reason="rule:metadata_paper_unselected",
                needs_clarification=True,
                clarification={
                    "message": "请选择要查询元数据的论文。",
                    "candidate_papers": readable,
                },
            )
    return IntentDecision(
        category=INTENT_CATEGORY_METADATA,
        route=ROUTE_METADATA,
        reason="rule:metadata:" + (hit_word or "action"),
        paper_ids=papers,
    )
