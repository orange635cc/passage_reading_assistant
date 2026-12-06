"""意图规则路由单元测试（r9 组⑦·7.1）：纯函数直测，无 HTTP 依赖。"""

import unittest

import app.qa_service as qa_service
from core.agent import intent as I


class IntentRouteTests(unittest.TestCase):
    def test_five_routes_each_hit(self):
        cases = [
            ("请生成一篇论文正文", I.ROUTE_REJECT),
            ("帮我速读 P1", I.ROUTE_SPEED_READ),
            ("比较 P1 和 P2 的方法", I.ROUTE_COMPARISON),
            ("P2 的作者是谁", I.ROUTE_METADATA),
            ("P1 用了什么数据集", I.ROUTE_RAG),
        ]
        for text, route in cases:
            decision = I.judge(text)
            self.assertEqual(decision.route, route, text)

    def test_out_of_scope_with_skill_words_still_rejected(self):
        decision = I.judge("速读 P1 并把结论扩写成正文")
        self.assertEqual(decision.route, I.ROUTE_REJECT)
        decision = I.judge("把 P1 全文翻译成中文")
        self.assertEqual(decision.route, I.ROUTE_REJECT)

    def test_structured_text_conflict_clarifies(self):
        decision = I.judge("速读 P1", action="speed_read", paper_ids=["P2"])
        self.assertTrue(decision.needs_clarification)

    def test_text_without_ref_follows_structured(self):
        decision = I.judge("", action="speed_read", paper_ids=["P3"])
        self.assertEqual(decision.route, I.ROUTE_SPEED_READ)
        self.assertEqual(decision.paper_ids, ["P3"])

    def test_deictic_multi_paper_clarifies_with_candidates(self):
        decision = I.judge("速读刚才那篇", readable_papers=["P1", "P2", "P3"])
        self.assertTrue(decision.needs_clarification)
        self.assertEqual(
            decision.clarification.get("candidate_papers"), ["P1", "P2", "P3"]
        )

    def test_deictic_single_paper_resolves(self):
        decision = I.judge("速读这篇论文", readable_papers=["P4"])
        self.assertEqual(decision.route, I.ROUTE_SPEED_READ)
        self.assertEqual(decision.paper_ids, ["P4"])

    def test_multi_task_unordered_clarifies(self):
        decision = I.judge("帮我速读 P1 并比较 P2 P3")
        self.assertTrue(decision.needs_clarification)

    def test_multi_task_ordered_clarifies_with_hint(self):
        decision = I.judge("先速读 P1 再比较 P1 P2 然后查作者")
        self.assertTrue(decision.needs_clarification)
        self.assertIn("多个任务", decision.clarification["message"])

    def test_ranking_request_flagged_not_ranked(self):
        decision = I.judge("给我这五篇排个名")
        self.assertTrue(decision.ranking_flagged)
        self.assertNotEqual(decision.route, I.ROUTE_REJECT)

    def test_comparison_bounds(self):
        decision = I.judge("比较 P1")
        self.assertTrue(decision.needs_clarification)
        decision = I.judge("比较这五篇")
        self.assertEqual(len(decision.paper_ids), 5)

    def test_empty_request_clarifies(self):
        decision = I.judge("")
        self.assertTrue(decision.needs_clarification)

    def test_judge_method_always_rule(self):
        for text in ("速读 P1", "比较 P1 P2", "P1 是什么", "生成论文正文", "随便看看"):
            decision = I.judge(text)
            self.assertEqual(decision.judge_method, "rule")

    def test_out_of_scope_superset_of_qa_service(self):
        for word in qa_service._OUT_OF_SCOPE:
            self.assertIn(word, I.OUT_OF_SCOPE_PATTERNS, word)

    def test_reason_records_rule_id_and_hit(self):
        decision = I.judge("帮我速读 P1")
        self.assertTrue(decision.reason.startswith("rule:speed_read:"))


if __name__ == "__main__":
    unittest.main()