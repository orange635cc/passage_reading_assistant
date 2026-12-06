"""模型优先意图判断纯函数模块（r12 增量，AR-33~AR-44）。

提示词构造、模型响应解析校验、本地信号裁决（reconcile）——零 app/infra
依赖、零 IO 零网络零配置读取（AR-44 纯函数性；模型调用注入点位于
app/agent_service.py 编排层）。

外发内容边界（AR-42）：仅四类内容（用户请求文本 / 封闭枚举 / 论文 ID
清单 / 面板结构化信号）；≤3000 字由 llm_client 既有截断兜底。
"""

import json
import re
from dataclasses import dataclass, field

from . import intent

# 六值封闭枚举（单一事实源：复用 intent 常量，防两处漂移）
CATEGORY_VALUES = (
    intent.INTENT_CATEGORY_SPEED_READ,      # speed_read
    intent.INTENT_CATEGORY_COMPARISON,      # comparison
    intent.INTENT_CATEGORY_METADATA,        # metadata_query
    intent.INTENT_CATEGORY_RAG_QA,          # paper_question
    intent.INTENT_CATEGORY_OUT_OF_SCOPE,    # out_of_scope
    intent.INTENT_CATEGORY_UNCLEAR,         # unclear
)

_TITLE_MAX_CHARS = 30
_PROMPT_BUDGET = 3000


class IntentModelParseError(Exception):
    """解析/校验失败（失败四值分类中 parse 与 invalid 的载体）。

    reason ∈ {"parse", "invalid"}；detail 为短枚举细则词
    （enum_violation / paper_not_subset / candidates_not_unclear /
    model_changed_refs / panel_mismatch / conflict_not_unclear）。
    """

    def __init__(self, reason, detail):
        super().__init__(reason + ":" + detail)
        self.reason = reason
        self.detail = detail


@dataclass
class ModelIntentOutcome:
    """模型意图判断结果（经解析与裁决后的规范化结构）。"""

    category: str
    paper_ids: list = field(default_factory=list)
    candidates: list = field(default_factory=list)
    reason: str = ""


# --- 提示词构造（design 2.4.1 模板全文）---

_PROMPT_TEMPLATE = """你是文献阅读助手的意图判断器。分析用户请求，从以下意图类别中选择恰好一个，并解析论文指向。

【可用论文清单】
{readable_block}

【意图类别】（封闭枚举，只能选这六个之一）
- speed_read：对单篇论文做五栏目速读整理
- comparison：比较 2–5 篇论文的异同
- metadata_query：查询作者、年份、出版物等论文元数据
- paper_question：基于论文正文回答内容问题
- out_of_scope：越界请求（生成/改写/翻译论文正文等超出工具能力范围）
- unclear：意图或论文指向无法确定

【论文指向规则】
1. 请求中出现论文编号（如 P1、第2篇）时，paper_ids 取对应论文
2. 指代词（这两篇、它们等）优先绑定已选论文；无法唯一消解时输出 unclear 并在 candidates 给出候选
3. paper_ids 必须是可用论文清单的子集
4. 指向只依据请求文本与已选论文推断，不凭空猜测

【已选论文】
{panel_block}

【用户请求】
{text}

【输出格式】
只输出一个 JSON 对象，不加解释，不加代码围栏。字段：
- category：意图类别（上述六值之一）
- paper_ids：论文编号数组（category 为 out_of_scope 或 unclear 时可为空数组）
- candidates：仅 category 为 unclear 时的候选论文数组，其余为空数组
- reason：判断理由（不超过 50 字）

【重要约束】
- 无法确定时倾向 unclear，不要勉强执行
- 请求越界（要求生成正文、全文翻译、润色改写等）时判 out_of_scope
- 只输出一个 JSON 对象"""


def build_user_message(text, readable_entries, panel_pids):
    """构造模型意图判断的单条用户消息（complete 的 question 参数）。

    readable_entries 为编排层预构的 [(paper_id, title)] 列表（IO 与渲染
    分离）；text 原文注入不截断（上游 handler 已限 1–500 字）。
    """
    if readable_entries:
        lines = []
        for paper_id, title in readable_entries:
            short = str(title or "")[:_TITLE_MAX_CHARS]
            lines.append("- {}：{}".format(paper_id, short) if short else "- {}".format(paper_id))
        readable_block = "\n".join(lines)
    else:
        readable_block = "（当前批次没有可读论文）"
    panel_block = "、".join(str(p) for p in (panel_pids or [])) if panel_pids else "（无）"
    return _PROMPT_TEMPLATE.format(
        readable_block=readable_block,
        panel_block=panel_block,
        text=str(text or ""),
    )


# --- 解析与校验管线（design 2.5.1 四步）---

_FENCE_RE = re.compile(r"^```[a-zA-Z0-9_-]*\s*\n(.*?)\n```\s*$", re.DOTALL)


def parse_model_intent(raw, readable):
    """解析模型响应为 ModelIntentOutcome；失败抛 IntentModelParseError。

    四步管线：类型门 → 围栏剥离 → JSON 解析 → 结构校验。
    """
    # ① 类型门
    if not isinstance(raw, str) or not raw.strip():
        raise IntentModelParseError("parse", "empty_response")

    # ② 围栏剥离：strip → ``` 围栏形态 → 首个 { 至末个 } 区间
    stripped = raw.strip()
    matched = _FENCE_RE.match(stripped)
    if matched:
        stripped = matched.group(1).strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start < 0 or end <= start:
        raise IntentModelParseError("parse", "no_json_object")
    segment = stripped[start : end + 1]

    # ③ JSON 解析
    try:
        data = json.loads(segment)
    except ValueError:
        raise IntentModelParseError("parse", "json_decode_failed")

    # ④ 结构校验
    if not isinstance(data, dict):
        raise IntentModelParseError("invalid", "not_dict")
    category = data.get("category")
    if category not in CATEGORY_VALUES:
        raise IntentModelParseError("invalid", "enum_violation")
    paper_ids = data.get("paper_ids", [])
    if not isinstance(paper_ids, list):
        raise IntentModelParseError("invalid", "paper_not_list")
    readable_set = set(readable or [])
    for pid in paper_ids:
        if pid not in readable_set:
            raise IntentModelParseError("invalid", "paper_not_subset")
    candidates = data.get("candidates", [])
    if not isinstance(candidates, list):
        raise IntentModelParseError("invalid", "candidates_not_list")
    for pid in candidates:
        if pid not in readable_set:
            raise IntentModelParseError("invalid", "candidate_not_readable")
    if candidates and category != intent.INTENT_CATEGORY_UNCLEAR:
        raise IntentModelParseError("invalid", "candidates_not_unclear")
    reason = data.get("reason", "")
    if not isinstance(reason, str):
        reason = ""
    return ModelIntentOutcome(
        category=category,
        paper_ids=[str(p) for p in paper_ids],
        candidates=[str(p) for p in candidates],
        reason=reason[:50],
    )


# --- reconcile 裁决（design 2.5.2 五条规则）---

def reconcile(outcome, text_refs, panel_pids, readable):
    """模型输出与本地信号一致性终审（模型是理解器不是覆盖器）。

    返回 ModelIntentOutcome：采纳（原样或转 unclear 含候选）；
    冲突抛 IntentModelParseError(reason="invalid", detail=细则)。

    规则：
    R1 显式指向不可变——text_refs 非空且与 model.paper_ids 集合不等
       → invalid(model_changed_refs)；
    R2 指代必须绑定面板——text_refs 空且 panel 非空且集合不等
       → invalid(panel_mismatch)；
    R3 双信号冲突须报 unclear——text_refs 与 panel 均非空且不等：
       模型判 unclear → 采纳澄清（候选=并集∩readable）；否则
       → invalid(conflict_not_unclear)；
    R4 无信号不猜——均空且 readable≥2 且 model 指向为真子集
       → 转采纳 unclear（候选=model candidates∩readable 或 readable）；
    R4' 唯一消解合法——readable 恰 1 篇或 model 指向=readable 全集 → 采纳；
    R5 默认采纳。
    """
    readable_set = set(readable or [])
    model_set = set(outcome.paper_ids or [])
    text_set = set(text_refs or [])
    panel_set = set(panel_pids or [])

    # R3：双信号冲突须报 unclear（text 与 panel 均非空且不等——须先于
    # R1 检查，否则 R1 分支会在冲突未审时直接采纳）
    if text_set and panel_set and text_set != panel_set:
        if outcome.category == intent.INTENT_CATEGORY_UNCLEAR:
            merged = (text_set | panel_set) & readable_set
            return _as_unclear(outcome, sorted(merged))
        raise IntentModelParseError("invalid", "conflict_not_unclear")

    # R1：显式指向不可变（模型不得改变用户明确写出的指向）
    if text_set:
        if model_set != text_set:
            if outcome.category == intent.INTENT_CATEGORY_UNCLEAR:
                return _as_unclear(outcome, sorted(text_set & readable_set) or sorted(text_set))
            raise IntentModelParseError("invalid", "model_changed_refs")
        return _adopt(outcome)

    # R2：指代必须绑定面板信号
    if panel_set and not text_set:
        if model_set != panel_set:
            if outcome.category == intent.INTENT_CATEGORY_UNCLEAR:
                return _as_unclear(outcome, sorted(panel_set & readable_set) or sorted(panel_set))
            raise IntentModelParseError("invalid", "panel_mismatch")
        return _adopt(outcome)

    # R4'：唯一消解合法（单篇或全量）
    if model_set == readable_set and readable_set:
        return _adopt(outcome)
    if len(readable_set) == 1:
        return _adopt(outcome)

    # R4：无信号不猜（真子集指向 → 转澄清）
    if not text_set and not panel_set and len(readable_set) >= 2:
        if model_set and model_set != readable_set and outcome.category != intent.INTENT_CATEGORY_OUT_OF_SCOPE:
            candidates = [p for p in outcome.candidates if p in readable_set]
            return _as_unclear(
                outcome,
                sorted(candidates) if candidates else sorted(readable_set),
            )

    # R5：默认采纳
    return _adopt(outcome)


def _adopt(outcome):
    return ModelIntentOutcome(
        category=outcome.category,
        paper_ids=list(outcome.paper_ids),
        candidates=[],
        reason=outcome.reason,
    )


def _as_unclear(outcome, candidates):
    return ModelIntentOutcome(
        category=intent.INTENT_CATEGORY_UNCLEAR,
        paper_ids=[],
        candidates=list(candidates),
        reason=outcome.reason or "reconcile:unclear",
    )