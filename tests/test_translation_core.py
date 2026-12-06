"""T152 双语纯函数层：归一化、哈希、语言、数值集、分段、解析与配额。"""

import unittest

from core.lang import LANG_EN, LANG_MIXED, LANG_UNDETERMINED, LANG_ZH
from core.translation import LIMITS, quota
from core.translation import text as ttext
from core.translation.parse import ParseError, parse_batch, validate_item
from core.translation.prompt import build_messages, build_segments
from tests.translation_support import translated_text


class NormalizeSourceTests(unittest.TestCase):
    def test_nfkc_and_zero_width_removed(self):
        self.assertEqual(ttext.normalize_source("ＡＢＣ\u200b １２３"), "ABC 123")
        self.assertEqual(ttext.normalize_source("\ufeffＭｅｔｈｏｄ\u00ad"), "Method")

    def test_whitespace_collapsed_and_trimmed(self):
        self.assertEqual(ttext.normalize_source("  a \t b\n\n c  "), "a b c")

    def test_none_and_non_string(self):
        self.assertEqual(ttext.normalize_source(None), "")
        self.assertEqual(ttext.normalize_source(123), "123")

    def test_idempotent(self):
        raw = "  Ｍｅｔｈｏｄ \u200d  A  \n 2 "
        once = ttext.normalize_source(raw)
        self.assertEqual(once, ttext.normalize_source(once))


class TextHashTests(unittest.TestCase):
    def test_prefix_and_length(self):
        value = ttext.text_hash("Method A")
        self.assertTrue(value.startswith("sha256:"))
        self.assertEqual(len(value), len("sha256:") + 64)

    def test_stable_across_normalization(self):
        self.assertEqual(ttext.text_hash("Method A"), ttext.text_hash("  Method\u200b   A "))

    def test_case_sensitive(self):
        self.assertNotEqual(ttext.text_hash("Method"), ttext.text_hash("method"))

    def test_fullwidth_equals_halfwidth(self):
        self.assertEqual(ttext.text_hash("ｆｕｌｌ"), ttext.text_hash("full"))

    def test_bucket_is_hash_prefix(self):
        value = ttext.text_hash("bucket probe")
        self.assertEqual(ttext.bucket_of(value), value[7:9])
        self.assertEqual(ttext.bucket_of(value[7:]), value[7:9])
        self.assertEqual(ttext.bucket_of(value.upper().replace("SHA256:", "")), value[7:9])

    def test_bucket_rejects_invalid(self):
        for bad in ("", "sha256:", "zz", "x", None):
            with self.assertRaises(ValueError):
                ttext.bucket_of(bad)


class LangAndSizeTests(unittest.TestCase):
    def test_detect_source_lang_four_values(self):
        self.assertEqual(ttext.detect_source_lang("This is an English sentence."), LANG_EN)
        self.assertEqual(ttext.detect_source_lang("这是一段中文原文内容"), LANG_ZH)
        self.assertEqual(ttext.detect_source_lang("方法数据 abcd"), LANG_MIXED)
        self.assertEqual(ttext.detect_source_lang("1234 5678"), LANG_UNDETERMINED)

    def test_should_translate_boundaries(self):
        self.assertFalse(ttext.should_translate("这是一段中文原文"))
        self.assertFalse(ttext.should_translate(""))
        self.assertFalse(ttext.should_translate("   "))
        self.assertFalse(ttext.should_translate("12345 6789"))
        self.assertFalse(ttext.should_translate("abc"))
        self.assertTrue(ttext.should_translate("abcd"))
        self.assertTrue(ttext.should_translate("Method", lang=LANG_EN))
        self.assertFalse(ttext.should_translate("abcde", lang=LANG_ZH))

    def test_chars_counts_raw_length(self):
        self.assertEqual(ttext.chars(None), 0)
        self.assertEqual(ttext.chars("abcd"), 4)

    def test_numeric_tokens_six_literal_classes(self):
        value = "Accuracy 92.5% rose 3 points; 12.5% vs 12.5%, run 4, score 0.87."
        tokens = ttext.numeric_tokens(value)
        self.assertEqual(tokens, ("92.5%", "3", "12.5%", "4", "0.87"))
        self.assertIsInstance(tokens, tuple)
        self.assertEqual(ttext.numeric_tokens("no numbers here"), ())


class SlotAndBudgetTests(unittest.TestCase):
    def test_build_slot_id_forms(self):
        self.assertEqual(quota.build_slot_id("card", "P1", "method", 2), "card:P1:method:2")
        self.assertEqual(quota.build_slot_id("qa", 0, "text", 1), "qa:0:1")
        self.assertEqual(quota.build_slot_id("qa", "result", "result"), "qa:result")
        self.assertEqual(
            quota.build_slot_id("table", "t_1a2b3c4d5e6f", "method", "P1"),
            "table:t_1a2b3c4d5e6f:method:P1",
        )
        self.assertEqual(
            quota.build_slot_id("citation", "P1-2-3", "quote"), "citation:P1-2-3"
        )

    def test_build_slot_id_rejects_unknown_kind(self):
        with self.assertRaises(ValueError):
            quota.build_slot_id("paper", "x", "text", 0)

    def test_parse_slot_id_roundtrip(self):
        self.assertEqual(
            quota.parse_slot_id("card:P1:method:2"),
            {"kind": "card", "owner": "P1", "field": "method", "index": 2},
        )
        self.assertEqual(
            quota.parse_slot_id("qa:1:0"),
            {"kind": "qa", "owner": "1", "field": "text", "index": 0},
        )
        self.assertEqual(
            quota.parse_slot_id("qa:result"),
            {"kind": "qa", "owner": "result", "field": "result", "index": None},
        )
        self.assertEqual(
            quota.parse_slot_id("table:t_1a2b3c4d5e6f:dataset:P2"),
            {"kind": "table", "owner": "t_1a2b3c4d5e6f", "field": "dataset", "index": "P2"},
        )
        self.assertEqual(
            quota.parse_slot_id("table:t_1a2b3c4d5e6f:caveat:0"),
            {"kind": "table", "owner": "t_1a2b3c4d5e6f", "field": "caveat", "index": 0},
        )
        self.assertEqual(
            quota.parse_slot_id("citation:P1-2-3"),
            {"kind": "citation", "owner": "P1-2-3", "field": "quote", "index": None},
        )

    def test_parse_slot_id_rejects_invalid(self):
        for bad in ("", "paper:1", "card:only", "caveat", None):
            with self.assertRaises(ValueError):
                quota.parse_slot_id(bad)

    def test_plan_order(self):
        slots = [{"order": 2}, {"order": 0}, {"order": 1}]
        self.assertEqual([item["order"] for item in quota.plan_order(slots)], [0, 1, 2])
        with self.assertRaises(ValueError):
            quota.plan_order([{"order": 1}, {"order": 1}])

    def test_budget_defaults_and_spending(self):
        budget = quota.TranslationBudget()
        self.assertEqual(budget.max_chars, LIMITS["task_chars"])
        self.assertEqual(budget.max_calls, LIMITS["task_calls"])
        self.assertTrue(budget.spend(3000))
        self.assertTrue(budget.spend(3000))
        self.assertTrue(budget.spend(3000))
        self.assertFalse(budget.spend(1))
        self.assertEqual(
            budget.snapshot(),
            {"used_calls": 3, "used_chars": 9000, "max_calls": 3, "max_chars": 9000},
        )

    def test_budget_char_limit(self):
        budget = quota.TranslationBudget(max_chars=100, max_calls=5)
        self.assertFalse(budget.spend(101))
        self.assertTrue(budget.spend(100))
        self.assertFalse(budget.can_spend(1))


class DisplayQuotaTests(unittest.TestCase):
    def test_nine_limits(self):
        self.assertEqual(
            dict(LIMITS),
            {
                "item": 400,
                "answer": 1600,
                "citation": 1200,
                "card": 3000,
                "table": 6000,
                "task_chars": 9000,
                "task_calls": 3,
                "request_chars": 3000,
                "segment_chars": 1500,
            },
        )
        self.assertLess(LIMITS["citation"], LIMITS["answer"])

    def test_item_cap_applies_to_every_kind(self):
        display = quota.DisplayQuota()
        verdict = display.consume("card", 10000)
        self.assertTrue(verdict["allowed"])
        self.assertEqual(verdict["chars"], LIMITS["item"])

    def test_answer_quota(self):
        display = quota.DisplayQuota()
        for _ in range(4):
            self.assertTrue(display.consume("qa", 400)["allowed"])
        verdict = display.consume("qa", 400)
        self.assertFalse(verdict["allowed"])
        self.assertEqual(verdict["hit"], "answer")

    def test_citation_sub_quota_and_answer_shared(self):
        display = quota.DisplayQuota()
        for _ in range(3):
            self.assertTrue(display.consume("citation", 400)["allowed"])
        verdict = display.consume("citation", 400)
        self.assertFalse(verdict["allowed"])
        self.assertEqual(verdict["hit"], "citation")
        self.assertEqual(display.answer_used, 1200)

    def test_card_and_table_quota(self):
        card = quota.DisplayQuota()
        for _ in range(7):
            self.assertTrue(card.consume("card", 400)["allowed"])
        self.assertEqual(card.consume("card", 400)["hit"], "card")
        table = quota.DisplayQuota()
        for _ in range(15):
            self.assertTrue(table.consume("table", 400)["allowed"])
        self.assertEqual(table.consume("table", 400)["hit"], "table")

    def test_unknown_kind_rejected(self):
        verdict = quota.DisplayQuota().consume("paper", 10)
        self.assertFalse(verdict["allowed"])
        self.assertEqual(verdict["hit"], "item")

    def test_summary_keys(self):
        display = quota.DisplayQuota()
        display.consume("qa", 10)
        display.consume("citation", 20)
        self.assertEqual(
            display.summary(),
            {"answer_used": 30, "citation_used": 20, "card_used": 0, "table_used": 0},
        )


class SegmentTests(unittest.TestCase):
    def test_greedy_segments_keep_items_whole(self):
        items = [
            {"id": index, "text": "x" * 400, "char_count": 400, "order": index}
            for index in range(10)
        ]
        segments = build_segments(items)
        self.assertEqual([len(segment) for segment in segments], [3, 3, 3, 1])
        for segment in segments:
            self.assertLessEqual(sum(item["char_count"] for item in segment), 1200)
        flat = [item["id"] for segment in segments for item in segment]
        self.assertEqual(flat, list(range(10)))

    def test_oversized_single_item_not_split(self):
        items = [{"id": 0, "text": "y" * 1600, "char_count": 1600, "order": 0}]
        segments = build_segments(items)
        self.assertEqual([len(segment) for segment in segments], [1])
        self.assertIs(segments[0][0], items[0])

    def test_item_beyond_request_limit_is_dropped(self):
        items = [
            {"id": 0, "text": "z" * 3001, "char_count": 3001, "order": 0},
            {"id": 1, "text": "ok text", "char_count": 7, "order": 1},
        ]
        segments = build_segments(items)
        self.assertEqual([item["id"] for segment in segments for item in segment], [1])

    def test_max_twenty_items_per_segment(self):
        items = [
            {"id": index, "text": "abcdefghij", "char_count": 10, "order": index}
            for index in range(25)
        ]
        segments = build_segments(items)
        self.assertEqual([len(segment) for segment in segments], [20, 5])

    def test_messages_shape(self):
        items = [{"id": 0, "text": "Hello world"}]
        messages = build_messages(items, "en", "zh")
        self.assertEqual([item["role"] for item in messages], ["system", "user"])
        self.assertIn("只输出译文", messages[0]["content"])
        self.assertIn('"src_lang": "en"', messages[1]["content"])
        self.assertIn('"dst_lang": "zh"', messages[1]["content"])


class ParseBatchTests(unittest.TestCase):
    def test_plain_json(self):
        self.assertEqual(
            parse_batch('[{"id":0,"text":"甲"},{"id":1,"text":"乙"}]', [0, 1]),
            {0: "甲", 1: "乙"},
        )

    def test_fenced_json(self):
        raw = '```json\n[{"id":3,"text":"丙"}]\n```'
        self.assertEqual(parse_batch(raw, [3]), {3: "丙"})

    def test_syntax_error(self):
        with self.assertRaises(ParseError) as ctx:
            parse_batch("not json", [0])
        self.assertEqual(ctx.exception.reason, "syntax")

    def test_structure_errors(self):
        cases = [
            ('{"id":0}', [0]),
            ("[1]", [0]),
            ('[{"id":0,"text":1}]', [0]),
            ('[{"id":true,"text":"a"}]', [0]),
            ('[{"id":0,"text":"a"}]', [0, 1]),
            ('[{"id":0,"text":"a"},{"id":0,"text":"b"}]', [0, 1]),
        ]
        for raw, ids in cases:
            with self.assertRaises(ParseError) as ctx:
                parse_batch(raw, ids)
            self.assertEqual(ctx.exception.reason, "structure")


class ValidateItemTests(unittest.TestCase):
    SOURCE = "The method uses a transformer with 12 layers and shows 92.5% accuracy."

    def test_passes_valid_translation(self):
        ok, reason = validate_item(self.SOURCE, translated_text(self.SOURCE, 40), LANG_EN)
        self.assertTrue(ok)
        self.assertIsNone(reason)

    def test_empty(self):
        self.assertEqual(validate_item(self.SOURCE, "   ", LANG_EN), (False, "empty"))

    def test_echo(self):
        self.assertEqual(validate_item(self.SOURCE, self.SOURCE, LANG_EN), (False, "echo"))

    def test_lang_mismatch(self):
        value = "This translation stays in English although it is longer than source."
        self.assertEqual(validate_item(self.SOURCE, value, LANG_EN), (False, "lang_mismatch"))

    def test_numeric_mismatch(self):
        value = "该方法使用 transformer，共 13 层，准确率为 92.5%。"
        self.assertEqual(
            validate_item(self.SOURCE, value, LANG_EN), (False, "numeric_mismatch")
        )

    def test_ratio_rejected(self):
        source = "The method uses a transformer model for classification tasks."
        self.assertEqual(validate_item(source, "短", LANG_EN), (False, "ratio"))

    def test_zh_source_skips_echo_and_lang_checks(self):
        ok, _reason = validate_item("中文原文 12 层", "中文原文 12 层", LANG_ZH)
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()