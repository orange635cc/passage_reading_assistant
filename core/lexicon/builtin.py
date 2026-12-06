"""内置中英术语词表（常量，不写入数据目录）。"""

_SPECS = (
    ("研究方法", ("方法", "方式", "如何", "怎么", "实现", "技术"),
     ("method", "approach", "technique", "implementation")),
    ("模型方法", ("模型", "框架", "架构", "结构"),
     ("model", "framework", "architecture")),
    ("算法", ("算法", "流程"), ("algorithm", "pipeline")),
    ("数据集", ("数据", "数据集", "数据库", "语料", "样本", "基准"),
     ("dataset", "data", "corpus", "benchmark", "sample")),
    ("实验评估", ("实验", "评估", "测试", "验证", "评测"),
     ("experiment", "evaluation", "evaluate", "test", "benchmark")),
    ("结论", ("结果", "结论", "发现", "表明", "证明"),
     ("result", "conclusion", "finding", "show", "demonstrate")),
    ("指标", ("指标", "准确率", "召回", "精度", "性能", "效果"),
     ("metric", "accuracy", "recall", "precision", "performance", "f1", "bleu")),
    ("局限", ("局限", "不足", "缺点", "未来工作"),
     ("limitation", "drawback", "future work")),
    ("贡献", ("贡献", "创新", "新颖", "优势"),
     ("contribution", "novelty", "novel", "advantage")),
    ("训练", ("训练", "优化", "损失"), ("training", "train", "optimization", "loss")),
    ("生成", ("生成", "合成", "构建"), ("generation", "generate", "synthesis", "construct")),
    ("场景", ("场景", "环境", "布局", "房间", "物体"),
     ("scene", "environment", "layout", "room", "object")),
    ("检索", ("检索", "搜索", "查找"), ("retrieval", "search", "retrieve")),
    ("对比", ("对比", "比较", "区别", "差异"), ("comparison", "compare", "difference")),
    ("论证", ("论证", "说明", "解释", "阐述"),
     ("argue", "claim", "explain", "demonstrate")),
    ("问题", ("挑战", "问题", "难点"), ("challenge", "problem", "difficulty")),
    ("背景", ("背景", "动机", "目的", "为什么"),
     ("background", "motivation", "purpose", "why")),
    ("应用", ("应用", "用途"), ("application", "use case")),
)


def _has_cjk(text):
    return any("\u4e00" <= char <= "\u9fff" for char in text)


def _build():
    entries = []
    sequence = 0
    for domain, zh_words, en_words in _SPECS:
        for zh in zh_words:
            sequence += 1
            entry = {
                "entry_id": "lx_b_{:04d}".format(sequence),
                "zh": zh,
                "en": list(en_words),
                "source": "builtin",
                "domain": domain,
                "note": "",
            }
            if not entry["zh"] or not entry["en"]:
                raise ValueError("内置词条双侧不得为空: " + entry["entry_id"])
            if len(entry["zh"]) > 40 or len(entry["en"]) > 8:
                raise ValueError("内置词条超出长度上限: " + entry["entry_id"])
            if not _has_cjk(entry["zh"]) or any(_has_cjk(word) for word in entry["en"]):
                raise ValueError("内置词条语言对不匹配: " + entry["entry_id"])
            entries.append(entry)
    keys = [entry["zh"] for entry in entries]
    if len(keys) != len(set(keys)):
        raise ValueError("内置词条中文侧重复")
    return entries


BUILTIN_ENTRIES = _build()


def builtin_entries():
    return [dict(entry, en=list(entry["en"])) for entry in BUILTIN_ENTRIES]


def builtin_snapshot():
    return {"entries": builtin_entries(), "version": 1}