"""中英文分词与规约。"""

import re

_CJK = re.compile(r"[\u4e00-\u9fff]+")
_EN = re.compile(r"[A-Za-z][A-Za-z0-9\-]*|\d+(?:\.\d+)?%?")

_STOPWORDS = {
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "上",
    "也", "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看", "好",
    "这", "那", "与", "及", "或", "为", "以", "其", "对", "被", "而",
    "the", "a", "an", "of", "to", "and", "in", "is", "are", "for", "on",
    "with", "as", "by", "at", "from", "that", "this", "it", "we", "our",
    "be", "can", "which", "was", "were", "been", "has", "have", "had", "not",
}


def _stem(word):
    for suffix in ("ing", "edly", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def terms(text):
    if not text:
        return []
    output = []
    for block in _CJK.findall(text):
        for index in range(len(block) - 1):
            output.append(block[index : index + 2])
        if len(block) == 1:
            output.append(block)
    for match in _EN.findall(text):
        word = match.lower()
        if word in _STOPWORDS:
            continue
        output.append(_stem(word))
    seen = set()
    result = []
    for term in output:
        if term in _STOPWORDS or term in seen:
            continue
        seen.add(term)
        result.append(term)
    return result

_BILINGUAL_HINTS = (
    (("方法", "方式", "如何", "怎么", "实现", "技术"), ("method", "approach", "technique", "implementation")),
    (("模型", "框架", "架构", "结构"), ("model", "framework", "architecture")),
    (("算法", "流程"), ("algorithm", "pipeline")),
    (("数据", "数据集", "数据库", "语料", "样本", "基准"), ("dataset", "data", "corpus", "benchmark", "sample")),
    (("实验", "评估", "测试", "验证", "评测"), ("experiment", "evaluation", "evaluate", "test", "benchmark")),
    (("结果", "结论", "发现", "表明", "证明"), ("result", "conclusion", "finding", "show", "demonstrate")),
    (("指标", "准确率", "召回", "精度", "性能", "效果"), ("metric", "accuracy", "recall", "precision", "performance", "f1", "bleu")),
    (("局限", "不足", "缺点", "未来工作"), ("limitation", "drawback", "future work")),
    (("贡献", "创新", "新颖", "优势"), ("contribution", "novelty", "novel", "advantage")),
    (("训练", "优化", "损失"), ("training", "train", "optimization", "loss")),
    (("生成", "合成", "构建"), ("generation", "generate", "synthesis", "construct")),
    (("场景", "环境", "布局", "房间", "物体"), ("scene", "environment", "layout", "room", "object")),
    (("检索", "搜索", "查找"), ("retrieval", "search", "retrieve")),
    (("对比", "比较", "区别", "差异"), ("comparison", "compare", "difference")),
    (("论证", "说明", "解释", "阐述"), ("argue", "claim", "explain", "demonstrate")),
    (("挑战", "问题", "难点"), ("challenge", "problem", "difficulty")),
    (("背景", "动机", "目的", "为什么"), ("background", "motivation", "purpose", "why")),
    (("应用", "用途"), ("application", "use case")),
)

_EN_WORD = re.compile(r"[a-z][a-z0-9\-]*")


def _has_cjk(text):
    return any("\u4e00" <= char <= "\u9fff" for char in text)


def expand_terms(text, base_terms=None):
    """补充跨语言检索词：中文提问补英文术语，英文提问补中文双字词。"""
    base = list(terms(text) if base_terms is None else base_terms)
    if not text:
        return base
    additions = []
    if _has_cjk(text):
        for zh_words, en_words in _BILINGUAL_HINTS:
            if any(word in text for word in zh_words):
                additions.extend(en_words)
    lowered = text.lower()
    english = set(_EN_WORD.findall(lowered))
    if english:
        for zh_words, en_words in _BILINGUAL_HINTS:
            if any(word in english for word in en_words):
                for zh_word in zh_words:
                    additions.extend(terms(zh_word))
    if not additions:
        return base
    seen = set(base)
    output = list(base)
    for word in additions:
        for candidate in (word, _stem(word)):
            if not candidate or candidate in seen:
                continue
            seen.add(candidate)
            output.append(candidate)
    return output