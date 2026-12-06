"""引用定位与数值核验单元测试（T79）。"""

import unittest

from core import anchor
from core.naming import anchor_label
from core.quotecheck import strip_unverified_numbers, verify_numbers


class FakeContext:
    def __init__(self, paragraphs, pages=2, readable=None):
        self._texts = {}
        for item in paragraphs:
            self._texts[(item["page"], item["para"])] = item["text"]
        self._pages = pages
        self._readable = set(readable if readable is not None else ["P1"])

    def is_readable(self, paper_id):
        return paper_id in self._readable

    def page_count(self, paper_id):
        return self._pages

    def paragraph(self, paper_id, page, para):
        return self._texts.get((page, para))


TEXTS = [
    {"page": 1, "para": 1, "text": "本文提出一种段落级检索方法，并在两个数据集上验证。"},
    {"page": 1, "para": 2, "text": "实验结果显示准确率达到 92.5%，显著优于基线方法。"},
    {"page": 2, "para": 1, "text": "局限在于样本规模较小，未来工作将扩展语料范围。"},
]


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.context = FakeContext(TEXTS, pages=2)

    def test_valid_anchor_returns_verified_result(self):
        result = anchor.verify(
            {"paper_id": "P1", "page": 1, "para": 2, "quote": "准确率达到 92.5%"},
            self.context,
        )
        self.assertIsNotNone(result)
        self.assertTrue(result["verified"])
        self.assertEqual(result["paper_id"], "P1")
        self.assertEqual(result["page"], 1)
        self.assertEqual(result["para"], 2)
        self.assertEqual(result["label"], "P1 · 第 1 页 · 第 2 段")

    def test_quote_must_be_substring(self):
        self.assertIsNone(
            anchor.verify(
                {"paper_id": "P1", "page": 1, "para": 2, "quote": "准确率达到 99%"},
                self.context,
            )
        )

    def test_whitespace_is_normalized_before_matching(self):
        result = anchor.verify(
            {"paper_id": "P1", "page": 1, "para": 1, "quote": "本文提出  一种段落级检索方法"},
            self.context,
        )
        self.assertIsNotNone(result)
        self.assertEqual(result["quote"], "本文提出 一种段落级检索方法")

    def test_page_out_of_range(self):
        for page in (0, 3, -1, "1", None):
            self.assertIsNone(
                anchor.verify(
                    {"paper_id": "P1", "page": page, "para": 1, "quote": "本文提出"},
                    self.context,
                )
            )

    def test_paragraph_out_of_range(self):
        for para in (0, 3, -1, "1", None):
            self.assertIsNone(
                anchor.verify(
                    {"paper_id": "P1", "page": 1, "para": para, "quote": "本文提出"},
                    self.context,
                )
            )

    def test_unreadable_paper(self):
        self.assertIsNone(
            anchor.verify(
                {"paper_id": "P2", "page": 1, "para": 1, "quote": "本文提出"},
                self.context,
            )
        )

    def test_missing_fields(self):
        self.assertIsNone(anchor.verify(None, self.context))
        self.assertIsNone(anchor.verify({"page": 1}, self.context))
        self.assertIsNone(
            anchor.verify({"paper_id": "P1", "page": 1, "para": 1, "quote": ""}, self.context)
        )

    def test_long_quote_truncated_to_limit(self):
        text = "第一句。" + "内容" * 400 + "。"
        context = FakeContext([{"page": 1, "para": 1, "text": text}], pages=1)
        result = anchor.verify(
            {"paper_id": "P1", "page": 1, "para": 1, "quote": text},
            context,
        )
        self.assertIsNotNone(result)
        self.assertLessEqual(len(result["quote"]), anchor.MAX_QUOTE_CHARS)

    def test_verify_all_splits_valid_and_rejected(self):
        anchors = [
            {"paper_id": "P1", "page": 1, "para": 1, "quote": "本文提出"},
            {"paper_id": "P1", "page": 9, "para": 1, "quote": "本文提出"},
            {"paper_id": "P1", "page": 1, "para": 2, "quote": "不存在的句子"},
        ]
        valid, rejected = anchor.verify_all(anchors, self.context)
        self.assertEqual(len(valid), 1)
        self.assertEqual(len(rejected), 2)

    def test_all_rejected_returns_empty(self):
        valid, rejected = anchor.verify_all(
            [{"paper_id": "P1", "page": 9, "para": 1, "quote": "x"}], self.context
        )
        self.assertEqual(valid, [])
        self.assertEqual(len(rejected), 1)

    def test_label_format_is_unique(self):
        first = anchor_label("P1", 1, 1)
        second = anchor_label("P1", 1, 2)
        self.assertNotEqual(first, second)
        self.assertEqual(first, "P1 · 第 1 页 · 第 1 段")


class QuoteCheckTests(unittest.TestCase):
    def test_all_numbers_present(self):
        self.assertEqual(verify_numbers("准确率 92.5%，样本 1200 条", "准确率 92.5%，样本 1200 条"), [])

    def test_missing_number_detected(self):
        self.assertEqual(verify_numbers("准确率 95%", "准确率 92.5%"), ["95%"])

    def test_strip_replaces_missing_numbers(self):
        result = strip_unverified_numbers("准确率 95%，样本 1200 条", "准确率 92.5%，样本 1200 条")
        self.assertIn("论文未明确说明", result)
        self.assertIn("1200", result)
        self.assertNotIn("95", result)

    def test_strip_keeps_claim_when_all_verified(self):
        claim = "准确率 92.5%"
        self.assertEqual(strip_unverified_numbers(claim, claim), claim)

    def test_empty_claim(self):
        self.assertEqual(verify_numbers("", "文本"), [])
        self.assertEqual(strip_unverified_numbers("", "文本"), "")


if __name__ == "__main__":
    unittest.main()