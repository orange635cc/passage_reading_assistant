"""五栏目与四维度归类规则表。"""

from .retrieval.thresholds import COLUMN_ORDER

COLUMN_RULES = {
    "research_question": {
        "headers": ["introduction", "引言", "问题", "motivation", "background"],
        "keywords": ["研究问题", "本文提出", "旨在", "we propose", "aim to", "problem", "本文研究"],
        "position": 1.15,
    },
    "method": {
        "headers": ["method", "approach", "methodology", "方法", "模型", "算法"],
        "keywords": ["方法", "算法", "模型", "framework", "architecture", "we use", "propose", "机制"],
        "position": 1.00,
    },
    "data": {
        "headers": ["data", "dataset", "experiment", "数据", "实验", "数据集"],
        "keywords": ["数据集", "dataset", "语料", "corpus", "样本", "benchmark", "实验设置"],
        "position": 1.00,
    },
    "conclusion": {
        "headers": ["conclusion", "result", "结论", "结果", "discussion", "discussions"],
        "keywords": ["结论", "结果表明", "we find", "conclusion", "outperform", "显著", "优于"],
        "position": 1.15,
    },
    "limitation": {
        "headers": ["limitation", "局限", "future work", "不足", "discussion"],
        "keywords": ["局限", "不足", "limitation", "future work", "尚未", "局限在于"],
        "position": 1.00,
    },
}

_DIMENSION_TERMS = {
    "method": ["方法", "模型", "算法", "framework", "approach", "architecture", "机制"],
    "dataset": ["数据集", "数据", "语料", "dataset", "corpus", "benchmark", "样本"],
    "metric": ["指标", "准确率", "召回", "f1", "precision", "recall", "accuracy", "bleu", "性能"],
    "conclusion": ["结论", "结果表明", "conclusion", "outperform", "we find", "结果", "优于"],
}


def score_column(text, column):
    rule = COLUMN_RULES.get(column)
    if not rule:
        return 0.0
    lowered = (text or "").lower()
    score = 0.0
    for keyword in rule["keywords"]:
        if keyword.lower() in lowered:
            score += 1.0
    for header in rule["headers"]:
        if header.lower() in lowered:
            score += 0.5
    return score


def assign_sections(paragraphs):
    result = {column: [] for column in COLUMN_ORDER}
    for paragraph in paragraphs:
        text = paragraph.get("text", "")
        best_column = None
        best_score = 0.0
        for column in COLUMN_ORDER:
            value = score_column(text, column)
            hint = str(paragraph.get("section_hint") or "").lower()
            if any(header == hint for header in COLUMN_RULES[column]["headers"]):
                value += 2.0
            if value > best_score:
                best_score = value
                best_column = column
        if best_column:
            result[best_column].append(paragraph)
    for column, items in result.items():
        items.sort(key=lambda item: score_column(item.get("text", ""), column), reverse=True)
    return result


def dimension_terms(dimension):
    return list(_DIMENSION_TERMS.get(dimension, [dimension]))
