"""r12 意图模型纯函数单测（tasks 4.1）：零网络零 IO 直测。

覆盖：提示词构造 / 围栏容错 / 枚举与子集校验 / 非 JSON 失败 /
reconcile 五条裁决 / 结构与 import 白名单（AR-42/AR-37/AR-44）。
"""

import ast
import os
import unittest

from core.agent import intent as I
from core.agent import intent_model as M
from core.agent.intent_model import IntentModelParseError, ModelIntentOutcome

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

READABLE = ["P1", "P2", "P3"]
ENTRIES = [("P1", "Attention-Based Robotic Grasping"), ("P2", "VLMBench"), ("P3", "SAGE Benchmark")]


def _ok(category, paper_ids=None, candidates=None):
    return ModelIntentOutcome(
        category=category,
        paper_ids=paper_ids or [],
        candidates=candidates or [],
        reason="test",
    )


class BuildUserMessageTests(unittest.TestCase):
    def test_six_categories_in_prompt(self):
        message = M.build_user_message("整理P1，P2两篇论文的差别", ENTRIES, ["P1"])
        for category in M.CATEGORY_VALUES:
            self.assertIn(category, message, category)

    def test_category_values_match_intent_constants(self):
        self.assertEqual(
            set(M.CATEGORY_VALUES),
            {
                I.INTENT_CATEGORY_SPEED_READ,
                I.INTENT_CATEGORY_COMPARISON,
                I.INTENT_CATEGORY_METADATA,
                I.INTENT_CATEGORY_RAG_QA,
                I.INTENT_CATEGORY_OUT_OF_SCOPE,
                I.INTENT_CATEGORY_UNCLEAR,
            },
        )

    def test_placeholder_states(self):
        self.assertIn("（当前批次没有可读论文）", M.build_user_message("x", [], []))
        self.assertIn("（无）", M.build_user_message("x", ENTRIES, []))
        self.assertIn("- P1：Attention-Based Robotic Graspi", M.build_user_message("x", ENTRIES, ["P1"]))
        self.assertIn("已选论文", M.build_user_message("x", ENTRIES, ["P1"]))

    def test_request_text_injected_verbatim(self):
        message = M.build_user_message("整理P1，P2两篇论文的差别", ENTRIES, [])
        self.assertIn("整理P1，P2两篇论文的差别", message)

    def test_prompt_length_within_budget(self):
        long_entries = [("P%d" % i, "标题" * 10) for i in range(1, 6)]
        message = M.build_user_message("很长的问题" * 50, long_entries, ["P1", "P2"])
        self.assertLess(len(message), 3000)

    def test_no_credential_or_paper_body(self):
        message = M.build_user_message("整理P1，P2两篇论文的差别", ENTRIES, ["P1"])
        lowered = message.lower()
        for word in ("api_key", "token", "authorization", "credential", "secret"):
            self.assertNotIn(word, lowered, word)


class ParseModelIntentTests(unittest.TestCase):
    RAW = '{"category":"comparison","paper_ids":["P1","P2"],"candidates":[],"reason":"比较两篇"}'

    def test_plain_json(self):
        outcome = M.parse_model_intent(self.RAW, READABLE)
        self.assertEqual(outcome.category, "comparison")
        self.assertEqual(outcome.paper_ids, ["P1", "P2"])

    def test_fenced_json(self):
        outcome = M.parse_model_intent("```json\n" + self.RAW + "\n```", READABLE)
        self.assertEqual(outcome.category, "comparison")

    def test_bare_fence(self):
        outcome = M.parse_model_intent("```\n" + self.RAW + "\n```", READABLE)
        self.assertEqual(outcome.category, "comparison")

    def test_surrounding_text(self):
        outcome = M.parse_model_intent("分析结果：\n" + self.RAW + "\n希望有帮助。", READABLE)
        self.assertEqual(outcome.category, "comparison")

    def test_six_categories_pass(self):
        for category in M.CATEGORY_VALUES:
            raw = '{"category":"%s","paper_ids":["P1"],"candidates":[],"reason":""}' % category
            outcome = M.parse_model_intent(raw, READABLE)
            self.assertEqual(outcome.category, category)

    def test_parse_failures(self):
        for bad in ("", "   ", "纯文本没有 JSON", '{"category":"compa', "[1, 2]"):
            with self.assertRaises(IntentModelParseError) as ctx:
                M.parse_model_intent(bad, READABLE)
            self.assertEqual(ctx.exception.reason, "parse", bad)

    def test_invalid_enum(self):
        with self.assertRaises(IntentModelParseError) as ctx:
            M.parse_model_intent('{"category":"rag_qa","paper_ids":[]}', READABLE)
        self.assertEqual(ctx.exception.reason, "invalid")
        self.assertEqual(ctx.exception.detail, "enum_violation")

    def test_invalid_paper_not_subset(self):
        with self.assertRaises(IntentModelParseError) as ctx:
            M.parse_model_intent('{"category":"comparison","paper_ids":["P9"]}', READABLE)
        self.assertEqual(ctx.exception.detail, "paper_not_subset")

    def test_invalid_candidates_not_unclear(self):
        raw = '{"category":"comparison","paper_ids":["P1"],"candidates":["P2"],"reason":""}'
        with self.assertRaises(IntentModelParseError) as ctx:
            M.parse_model_intent(raw, READABLE)
        self.assertEqual(ctx.exception.detail, "candidates_not_unclear")

    def test_invalid_paper_not_list(self):
        with self.assertRaises(IntentModelParseError) as ctx:
            M.parse_model_intent('{"category":"speed_read","paper_ids":"P1"}', READABLE)
        self.assertEqual(ctx.exception.detail, "paper_not_list")


class ReconcileTests(unittest.TestCase):
    def test_r1_model_changed_explicit_refs_rejected(self):
        with self.assertRaises(IntentModelParseError) as ctx:
            M.reconcile(_ok("comparison", ["P1", "P2"]), ["P1"], None, READABLE)
        self.assertEqual(ctx.exception.detail, "model_changed_refs")

    def test_r1_consistent_adopted(self):
        outcome = M.reconcile(_ok("comparison", ["P1", "P2"]), ["P2", "P1"], None, READABLE)
        self.assertEqual(outcome.category, "comparison")
        self.assertEqual(outcome.paper_ids, ["P1", "P2"])

    def test_r2_panel_mismatch_rejected(self):
        with self.assertRaises(IntentModelParseError) as ctx:
            M.reconcile(_ok("comparison", ["P1", "P3"]), [], ["P1", "P2"], READABLE)
        self.assertEqual(ctx.exception.detail, "panel_mismatch")

    def test_r2_consistent_adopted(self):
        outcome = M.reconcile(_ok("comparison", ["P1", "P2"]), [], ["P2", "P1"], READABLE)
        self.assertEqual(outcome.category, "comparison")

    def test_r3_conflict_unclear_adopted_with_candidates(self):
        outcome = M.reconcile(_ok("unclear", [], ["P1"]), ["P1"], ["P2"], ["P1", "P2"])
        self.assertEqual(outcome.category, "unclear")
        self.assertEqual(set(outcome.candidates), {"P1", "P2"})

    def test_r3_conflict_executable_rejected(self):
        with self.assertRaises(IntentModelParseError) as ctx:
            M.reconcile(_ok("comparison", ["P1"]), ["P1"], ["P2"], ["P1", "P2"])
        self.assertEqual(ctx.exception.detail, "conflict_not_unclear")

    def test_r4_no_signal_subset_converted_to_unclear(self):
        outcome = M.reconcile(
            _ok("comparison", ["P1", "P2"]), [], [], ["P1", "P2", "P3", "P4", "P5"]
        )
        self.assertEqual(outcome.category, "unclear")
        self.assertEqual(set(outcome.candidates), {"P1", "P2", "P3", "P4", "P5"})

    def test_r4prime_single_readable_adopted(self):
        outcome = M.reconcile(_ok("speed_read", ["P1"]), [], [], ["P1"])
        self.assertEqual(outcome.category, "speed_read")

    def test_r4prime_full_set_adopted(self):
        outcome = M.reconcile(_ok("comparison", ["P1", "P2"]), [], [], ["P1", "P2"])
        self.assertEqual(outcome.category, "comparison")

    def test_r5_out_of_scope_adopted(self):
        outcome = M.reconcile(_ok("out_of_scope"), [], [], READABLE)
        self.assertEqual(outcome.category, "out_of_scope")

    def test_user_actual_phrase_full_chain(self):
        # 用户实测话术：模型判 comparison+{P1,P2} 且文本显式 {P1,P2} → 采纳
        text_refs = I.extract_paper_refs("整理P1，P2的异同")
        self.assertEqual(text_refs, ["P1", "P2"])
        outcome = M.reconcile(_ok("comparison", ["P1", "P2"]), text_refs, None, READABLE)
        self.assertEqual(outcome.category, "comparison")


class StructureTests(unittest.TestCase):
    def test_outcome_defaults(self):
        outcome = ModelIntentOutcome(category="unclear")
        self.assertEqual(outcome.paper_ids, [])
        self.assertEqual(outcome.candidates, [])
        self.assertEqual(outcome.reason, "")

    def test_import_whitelist(self):
        path = os.path.join(PROJECT_ROOT, "core", "agent", "intent_model.py")
        with open(path, "r", encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    modules.add("core.agent.intent")
                else:
                    modules.add((node.module or "").split(".")[0])
        self.assertLessEqual(
            modules, {"json", "re", "dataclasses", "core.agent.intent"}, modules
        )

    def test_parse_error_attributes(self):
        error = IntentModelParseError("invalid", "enum_violation")
        self.assertEqual(error.reason, "invalid")
        self.assertEqual(error.detail, "enum_violation")


if __name__ == "__main__":
    unittest.main()