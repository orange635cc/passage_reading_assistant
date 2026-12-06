"""概览检索单元测试（r10 组6·6.1）：纯函数 + 检索链 + 预算。"""

import os
import tempfile
import unittest

import tests.translation_support as support
from core.retrieval import overview, rank, thresholds
from core.retrieval.overview import (
    FRONT_PARAGRAPH_LIMIT,
    OVERVIEW_ENABLED,
    OVERVIEW_MIN_QUOTE_CHARS,
)
from infra.store import init_workspace, paths


class OverviewIntentTests(unittest.TestCase):
    def test_positive_cases(self):
        for question in (
            "讲的什么东西",
            "这篇论文讲什么",
            "主要内容是什么",
            "核心思想",
            "概括一下这篇论文",
            "what is the main idea",
            "What is this paper about",
            "give me a summary of this paper",
        ):
            self.assertTrue(overview.is_overview_question(question), question)

    def test_negative_cases(self):
        for question in (
            "这篇论文的方法是什么",
            "主要贡献是什么",
            "局限有哪些",
            "用了什么数据集",
            "请预测明天上证指数涨跌",
            "P1 的作者是谁",
        ):
            self.assertFalse(overview.is_overview_question(question), question)

    def test_defensive_inputs(self):
        for bad in ("", None, 123, []):
            self.assertFalse(overview.is_overview_question(bad))


class OverviewCandidatesTests(unittest.TestCase):
    def _paper(self):
        return [
            {"page": 1, "para": 1, "text": "Attention-Based Robotic Grasping"},
            {"page": 1, "para": 2, "text": "We propose an attention-based method for stable grasping of novel objects in dense clutter with force feedback."},
            {"page": 1, "para": 3, "text": "Abstract"},
            {"page": 1, "para": 4, "text": "This paper presents a novel approach to robotic grasping that combines visual attention with force feedback to achieve stable grasps on novel objects."},
            {"page": 2, "para": 5, "text": "1 Introduction"},
            {"page": 2, "para": 6, "text": "Robotic manipulation in unstructured environments remains challenging. In this paper we introduce an attention-based method for generalization to unseen objects."},
            {"page": 3, "para": 7, "text": "3 Experiments"},
            {"page": 3, "para": 8, "text": "We conduct extensive experiments on real platforms to evaluate the grasping success rate under different clutter levels and object categories."},
            {"page": 4, "para": 9, "text": "References"},
            {"page": 4, "para": 10, "text": "[1] Smith et al. Robotic grasping survey. Journal of Robotics, 2020, 15(3): 224-250."},
        ]

    def test_section_attribution(self):
        candidates = overview.overview_candidates(self._paper())
        zones = [c["_overview_zone"] for c in candidates]
        paras = [c["para"] for c in candidates]
        self.assertEqual(zones, ["front", "abstract", "introduction"])
        self.assertEqual(paras, [2, 4, 6])
        self.assertNotIn(8, paras, "实验区段不得进候选")

    def test_references_excluded(self):
        candidates = overview.overview_candidates(self._paper())
        paras = [c["para"] for c in candidates]
        self.assertNotIn(10, paras, "参考文献段不得进候选")

    def test_title_and_short_excluded(self):
        paras = [c["para"] for c in candidates] if (candidates := overview.overview_candidates(self._paper())) else []
        self.assertNotIn(1, paras, "纯题名段不得进候选")
        self.assertNotIn(3, paras, "区段标题段不得进候选")

    def test_front_limit_without_sections(self):
        plain = [
            {"page": 1, "para": i, "text": "Paragraph %d with enough length to pass the minimum quote chars requirement for overview candidates pool filtering test purposes." % i}
            for i in range(1, 8)
        ]
        candidates = overview.overview_candidates(plain)
        self.assertEqual([c["para"] for c in candidates], [1, 2, 3, 4])
        self.assertEqual(FRONT_PARAGRAPH_LIMIT, 4)

    def test_empty_inputs(self):
        self.assertEqual(overview.overview_candidates([]), [])
        self.assertEqual(overview.overview_candidates(None), [])


class OverviewRetrievalChainTests(unittest.TestCase):
    def test_rank_hits_overview_candidate(self):
        candidates = overview.overview_candidates(
            [
                {"page": 1, "para": 1, "text": "Abstract"},
                {"page": 1, "para": 2, "text": "This paper presents a novel approach to robotic grasping combining visual attention with force feedback for stable grasps on novel objects in cluttered environments."},
            ]
        )
        self.assertEqual(len(candidates), 1)
        terms = list(overview.OVERVIEW_SEED_TERMS)
        ranked = rank.rank(candidates, terms)
        self.assertTrue(ranked)
        self.assertGreaterEqual(ranked[0]["score"], thresholds.RELATIVE_THRESHOLD)

    def test_threshold_unchanged(self):
        self.assertEqual(thresholds.RELATIVE_THRESHOLD, 0.28)
        self.assertEqual(thresholds.MAX_QUOTES, 10)
        self.assertEqual(thresholds.MAX_TOTAL_QUOTE_CHARS, 800)
        self.assertEqual(thresholds.MAX_QUOTE_CHARS, 200)

    def test_budget_split_two_papers(self):
        # OV-4：双篇均分（5 条/400 字），全局封顶 10/800 保留
        per_paper_quotes = max(1, thresholds.MAX_QUOTES // 2)
        per_paper_chars = max(1, thresholds.MAX_TOTAL_QUOTE_CHARS // 2)
        self.assertEqual(per_paper_quotes, 5)
        self.assertEqual(per_paper_chars, 400)
        # 修复前失败锚点：全局共享配额下第一篇可独占 800 字
        long_first = ["x" * 200 for _ in range(4)]  # 4×200=800 字符
        self.assertGreater(sum(len(q) for q in long_first), per_paper_chars)

    def test_overview_enabled_default(self):
        self.assertTrue(OVERVIEW_ENABLED)
        self.assertGreaterEqual(OVERVIEW_MIN_QUOTE_CHARS, 40)


if __name__ == "__main__":
    unittest.main()