"""检索、排序、摘录与栏目规则单元测试（T78）。"""

import unittest

from core.columns import COLUMN_ORDER, assign_sections, dimension_terms, score_column
from core.retrieval.excerpt import clip, count_quotes
from core.retrieval.index import Index, IndexCache, build_index
from core.retrieval.rank import rank
from core.retrieval.thresholds import (
    MAX_QUOTE_CHARS,
    RELATIVE_THRESHOLD,
    is_hit,
)
from core.retrieval.tokenize import expand_terms, terms


PARAGRAPHS = [
    {
        "page": 1,
        "para": 1,
        "text": "本文研究检索增强生成中的证据定位问题，提出一种段落级索引方法。",
        "section_hint": "introduction",
    },
    {
        "page": 1,
        "para": 2,
        "text": "方法部分使用倒排索引与 BM25 变体对候选段落进行排序，并保留可解释因子。",
        "section_hint": "method",
    },
    {
        "page": 2,
        "para": 1,
        "text": "实验使用两个公开数据集，评价指标包括准确率与召回率，结果显示检索性能提升。",
        "section_hint": "experiment",
    },
    {
        "page": 2,
        "para": 2,
        "text": "局限在于样本规模较小，未来工作将扩展到更多领域与更长文档。",
        "section_hint": "limitation",
    },
]


class TokenizeTests(unittest.TestCase):
    def test_chinese_bigrams(self):
        self.assertEqual(terms("检索方法"), ["检索", "索方", "方法"])

    def test_single_chinese_char_kept(self):
        self.assertEqual(terms("猫"), ["猫"])

    def test_english_lowercase_and_stemming(self):
        self.assertIn("retriev", terms("Retrieval retrieved retrieving"))

    def test_stopwords_removed(self):
        result = terms("the method and our model")
        self.assertNotIn("the", result)
        self.assertNotIn("and", result)
        self.assertIn("method", result)

    def test_deduplicated_in_order(self):
        self.assertEqual(terms("数据集 数据集"), ["数据", "据集"])

    def test_empty_text(self):
        self.assertEqual(terms(""), [])


class IndexTests(unittest.TestCase):
    def test_build_and_search(self):
        index = Index("P1", 1, 2, PARAGRAPHS)
        hits = index.search(["检索"])
        self.assertEqual(hits, [0, 2])
        self.assertGreater(index.lengths[0], 0)

    def test_serialization_round_trip(self):
        index = Index("P1", 2, 2, PARAGRAPHS)
        restored = Index.from_dict(index.to_dict())
        self.assertEqual(restored.paper_id, "P1")
        self.assertEqual(restored.version, 2)
        self.assertEqual(restored.page_count, 2)
        self.assertEqual(restored.search(["检索"]), index.search(["检索"]))
        self.assertEqual(restored.lengths, index.lengths)

    def test_unknown_term_returns_empty(self):
        index = build_index(PARAGRAPHS, "P1")
        self.assertEqual(index.search(["不存在的词"]), [])

    def test_lru_cache_evicts_oldest(self):
        cache = IndexCache(max_items=2)
        first, second, third = object(), object(), object()
        cache.put("a", first)
        cache.put("b", second)
        cache.get("a")
        cache.put("c", third)
        self.assertIs(cache.get("a"), first)
        self.assertIsNone(cache.get("b"))
        self.assertIs(cache.get("c"), third)
        cache.clear()
        self.assertIsNone(cache.get("a"))


class RankTests(unittest.TestCase):
    def test_relevant_paragraph_ranks_first(self):
        query = terms("数据集 实验")
        ranked = rank(PARAGRAPHS, query)
        self.assertTrue(ranked)
        self.assertEqual(ranked[0]["index"], 2)
        self.assertEqual(ranked[0]["index"], PARAGRAPHS.index(PARAGRAPHS[2]))

    def test_scores_are_descending(self):
        ranked = rank(PARAGRAPHS, terms("检索方法"))
        scores = [item["score"] for item in ranked]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_factors_are_reported(self):
        ranked = rank(PARAGRAPHS, terms("检索"))
        for item in ranked:
            self.assertEqual(
                sorted(item["factors"]), ["bm25", "column", "position", "proximity"]
            )

    def test_header_weight_applies(self):
        paragraphs = [
            {"text": "检索 索引", "section_hint": "heading"},
            {"text": "检索 索引", "section_hint": "body"},
        ]
        ranked = rank(paragraphs, ["检索", "索引"])
        self.assertEqual(ranked[0]["index"], 0)
        self.assertGreater(ranked[0]["factors"]["position"], ranked[1]["factors"]["position"])

    def test_column_bonus(self):
        paragraphs = [
            {"text": "检索 索引", "section_hint": "method"},
            {"text": "检索 索引", "section_hint": "other"},
        ]
        ranked = rank(paragraphs, ["检索", "索引"], context={"columns": ["method"]})
        self.assertEqual(ranked[0]["factors"]["column"], 0.15)
        self.assertEqual(ranked[1]["factors"]["column"], 0.0)

    def test_empty_inputs(self):
        self.assertEqual(rank([], ["检索"]), [])
        self.assertEqual(rank(PARAGRAPHS, []), [])

    def test_no_hit_returns_empty_scores(self):
        self.assertEqual(rank(PARAGRAPHS, ["zzzz"]), [])

    def test_threshold_relative(self):
        self.assertTrue(is_hit(RELATIVE_THRESHOLD, True))
        self.assertFalse(is_hit(RELATIVE_THRESHOLD - 0.01, True))
        self.assertFalse(is_hit(1.0, False))


class ExcerptTests(unittest.TestCase):
    def test_short_paragraph_returned_verbatim(self):
        text = "短文。"
        self.assertEqual(clip(text, "短文"), text)

    def test_long_paragraph_is_substring_and_bounded(self):
        text = "这是一个很长的段落。" * 60
        quote = clip(text, "段落", MAX_QUOTE_CHARS)
        self.assertLessEqual(len(quote), MAX_QUOTE_CHARS)
        self.assertIn(quote, text)

    def test_empty_term_still_clips(self):
        text = "a" * 500
        quote = clip(text, "", MAX_QUOTE_CHARS)
        self.assertLessEqual(len(quote), MAX_QUOTE_CHARS)
        self.assertIn(quote, text)

    def test_count_quotes(self):
        self.assertEqual(count_quotes(["abc", "", None]), 3)


class ColumnsTests(unittest.TestCase):
    def test_each_paragraph_belongs_to_single_column(self):
        assigned = assign_sections(PARAGRAPHS)
        seen = []
        for column in COLUMN_ORDER:
            seen.extend(id(item) for item in assigned[column])
        self.assertEqual(len(seen), len(set(seen)))

    def test_expected_assignments(self):
        assigned = assign_sections(PARAGRAPHS)
        self.assertIn(PARAGRAPHS[0], assigned["research_question"])
        self.assertIn(PARAGRAPHS[1], assigned["method"])
        self.assertIn(PARAGRAPHS[2], assigned["data"])
        self.assertIn(PARAGRAPHS[3], assigned["limitation"])

    def test_score_column_ignores_unknown(self):
        self.assertEqual(score_column("方法", "unknown"), 0.0)
        self.assertGreater(score_column("本文提出研究问题", "research_question"), 0.0)

    def test_dimension_terms(self):
        self.assertIn("数据集", dimension_terms("dataset"))
        self.assertEqual(dimension_terms("custom"), ["custom"])


class CrossLanguageTests(unittest.TestCase):
    ENGLISH = [
        {
            "page": 1,
            "para": 1,
            "text": "We propose a novel method and evaluate it on a large dataset with three benchmark metrics.",
            "section_hint": "abstract",
        },
        {
            "page": 1,
            "para": 2,
            "text": "A limitation of this approach is the cost of training on larger scenes.",
            "section_hint": "limitation",
        },
    ]

    def test_chinese_question_expands_to_english_terms(self):
        expanded = expand_terms("这些论文使用了哪些数据库")
        self.assertIn("dataset", expanded)
        self.assertIn("data", expanded)

    def test_english_question_expands_to_chinese_bigrams(self):
        expanded = expand_terms("What method does the paper use for the dataset?")
        self.assertIn("方法", expanded)
        self.assertIn("数据", expanded)

    def test_unmatched_text_is_not_expanded(self):
        self.assertEqual(expand_terms("hello world"), terms("hello world"))

    def test_expansion_is_deterministic_and_deduplicated(self):
        first = expand_terms("论文的方法和数据集")
        self.assertEqual(first, expand_terms("论文的方法和数据集"))
        self.assertEqual(len(first), len(set(first)))

    def test_chinese_question_ranks_english_paragraph(self):
        ranked = rank(self.ENGLISH, expand_terms("这篇论文用了什么方法和数据集"))
        self.assertTrue(ranked)
        self.assertEqual(ranked[0]["index"], 0)
        self.assertGreaterEqual(ranked[0]["score"], RELATIVE_THRESHOLD)


if __name__ == "__main__":
    unittest.main()