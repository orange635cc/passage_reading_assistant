"""r15 组1：意图去重任务集合单元测试（r15 AR-67/AR-68/AR-69）。

纯函数直测，无 HTTP、无真实模型。修复前「生成速读卡」同时命中
「速读」「生成速读卡」被计为 2 个任务而误落澄清；本文件为红基线。
"""

import unittest

from core.agent import intent as I


class DetectTaskSetTests(unittest.TestCase):
    def test_speed_read_single(self):
        for text in ("生成速读卡", "速读这篇", "帮我快速阅读 P1", "speed read P1"):
            self.assertEqual(I.detect_task_set(text), ["speed_read"], text)

    def test_comparison_single(self):
        for text in (
            "比较一下",
            "对比一下",
            "横向比较",
            "生成对比表",
            "比较这两篇的异同",
            "compare P1 P2",
        ):
            self.assertEqual(I.detect_task_set(text), ["comparison"], text)

    def test_metadata_single(self):
        self.assertEqual(I.detect_task_set("P1 的作者是谁"), ["metadata_query"])

    def test_multi_task_sets(self):
        self.assertEqual(
            I.detect_task_set("速读并比较"), ["speed_read", "comparison"]
        )
        self.assertEqual(
            I.detect_task_set("比较 P1 和 P2，再看作者信息"),
            ["comparison", "metadata_query"],
        )
        self.assertEqual(
            I.detect_task_set("先速读 P1 再比较 P1 P2 然后查作者信息"),
            ["speed_read", "comparison", "metadata_query"],
        )

    def test_rag_question_not_a_task(self):
        self.assertEqual(I.detect_task_set("这篇讲了什么"), [])

    def test_empty_text(self):
        self.assertEqual(I.detect_task_set(""), [])
        self.assertEqual(I.detect_task_set(None), [])


class SingleTaskRouteTests(unittest.TestCase):
    def test_single_task_not_multi_task_clarified(self):
        cases = [
            ("生成速读卡", ["P1"], I.ROUTE_SPEED_READ),
            ("比较一下", ["P1", "P2"], I.ROUTE_COMPARISON),
            ("对比一下", ["P1", "P2"], I.ROUTE_COMPARISON),
            ("横向比较", ["P1", "P2"], I.ROUTE_COMPARISON),
            ("生成对比表", ["P1", "P2"], I.ROUTE_COMPARISON),
            ("比较这两篇的异同", ["P1", "P2"], I.ROUTE_COMPARISON),
        ]
        for text, papers, expected_route in cases:
            decision = I.judge(text, paper_ids=papers, readable_papers=papers)
            self.assertFalse(
                decision.reason.startswith("rule:multi_task"), text
            )
            self.assertEqual(decision.route, expected_route, text)

    def test_speed_read_phrase_resolves_single_readable(self):
        decision = I.judge("生成速读卡", readable_papers=["P1"])
        self.assertEqual(decision.route, I.ROUTE_SPEED_READ)
        self.assertEqual(decision.paper_ids, ["P1"])


class RealMultiTaskTests(unittest.TestCase):
    def test_multi_task_clarifies_without_claim(self):
        decision = I.judge("速读并比较", readable_papers=["P1", "P2"])
        self.assertTrue(decision.needs_clarification)
        self.assertNotIn("已执行", decision.clarification["message"])

    def test_ordered_multi_task_does_not_claim_executed(self):
        decision = I.judge("先速读 P1 再比较 P1 P2 然后查作者信息")
        self.assertTrue(decision.needs_clarification)
        self.assertIn("multi_task_ordered", decision.reason)
        self.assertNotIn("已执行", decision.clarification["message"])

    def test_multi_task_produces_no_route(self):
        decision = I.judge("速读并比较", readable_papers=["P1", "P2"])
        self.assertEqual(decision.route, I.ROUTE_CLARIFY)


class LegacySwitchTests(unittest.TestCase):
    def test_switch_off_restores_old_count(self):
        original = I.INTENT_TASK_SET_ENABLED
        try:
            I.INTENT_TASK_SET_ENABLED = False
            self.assertGreaterEqual(I._multi_task_count("生成速读卡"), 2)
            decision = I.judge(
                "生成速读卡", paper_ids=["P1"], readable_papers=["P1"]
            )
            self.assertTrue(decision.needs_clarification)
        finally:
            I.INTENT_TASK_SET_ENABLED = original

    def test_default_switch_enabled(self):
        self.assertTrue(I.INTENT_TASK_SET_ENABLED)


if __name__ == "__main__":
    unittest.main()