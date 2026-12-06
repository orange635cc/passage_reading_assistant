"""T121 语言判定单元测试。"""

import unittest

from core import lang


class DetectLangTests(unittest.TestCase):
    def test_pure_chinese(self):
        info = lang.detect_lang("这些论文使用了什么方法？")
        self.assertEqual(info["q_lang"], lang.LANG_ZH)
        self.assertEqual(info["answer_lang"], lang.LANG_ZH)
        self.assertFalse(info["is_mixed"])

    def test_pure_english(self):
        info = lang.detect_lang("What method do these papers use?")
        self.assertEqual(info["q_lang"], lang.LANG_EN)
        self.assertEqual(info["answer_lang"], lang.LANG_EN)

    def test_mixed_45_55_falls_back_to_chinese(self):
        info = lang.detect_lang("这" * 9 + "abcdefghijk")
        self.assertEqual(info["q_lang"], lang.LANG_ZH)
        self.assertTrue(info["is_mixed"])

    def test_mixed_50_50_falls_back_to_chinese(self):
        info = lang.detect_lang("中" * 10 + "a" * 10)
        self.assertEqual(info["q_lang"], lang.LANG_ZH)
        self.assertTrue(info["is_mixed"])

    def test_undetermined_uses_chinese_answer(self):
        for text in ("F1?", "2024", "α=0.05"):
            info = lang.detect_lang(text)
            self.assertEqual(info["q_lang"], lang.LANG_UNDETERMINED, text)
            self.assertEqual(info["answer_lang"], lang.LANG_ZH, text)

    def test_explicit_english_only_changes_answer(self):
        info = lang.detect_lang("请用英文回答：这些论文用了什么方法？")
        self.assertEqual(info["q_lang"], lang.LANG_ZH)
        self.assertEqual(info["answer_lang"], lang.LANG_EN)
        self.assertTrue(info["overridden"])

    def test_translation_request_detected(self):
        for text in ("请全文翻译这篇论文", "整篇翻译成中文", "把整节翻译一下"):
            self.assertTrue(lang.detect_lang(text)["refuse_translation"], text)

    def test_deterministic(self):
        text = "这些论文的 method 是什么"
        first = lang.detect_lang(text)
        for _ in range(100):
            self.assertEqual(lang.detect_lang(text), first)


class ParagraphAndPaperLangTests(unittest.TestCase):
    def test_paragraph_language(self):
        self.assertEqual(lang.detect_paragraph_lang("这是一段中文内容"), lang.LANG_ZH)
        self.assertEqual(lang.detect_paragraph_lang("this is english text"), lang.LANG_EN)
        self.assertEqual(lang.detect_paragraph_lang("中文ab"), lang.LANG_MIXED)
        self.assertEqual(lang.detect_paragraph_lang("123 ---"), lang.LANG_OTHER)

    def test_paper_language_sampling(self):
        paragraphs = [
            {"page": 1, "para": 1, "text": "这是一篇中文论文的标题"},
            {"page": 1, "para": 2, "text": "摘要：本文研究检索方法。"},
            {"page": 1, "para": 3, "text": "关键词：检索；问答"},
        ]
        self.assertEqual(lang.detect_paper_language(paragraphs), lang.LANG_ZH)
        english = [
            {"page": 1, "para": 1, "text": "A study of retrieval methods"},
            {"page": 1, "para": 2, "text": "Abstract: we study retrieval."},
        ]
        self.assertEqual(lang.detect_paper_language(english), lang.LANG_EN)

    def test_paper_mixed(self):
        paragraphs = [
            {"page": 1, "para": 1, "text": "中文ab"},
            {"page": 1, "para": 2, "text": "中文ab"},
        ]
        self.assertEqual(lang.detect_paper_language(paragraphs), lang.LANG_MIXED)

    def test_empty_paper_is_other(self):
        self.assertEqual(lang.detect_paper_language([]), lang.LANG_OTHER)


if __name__ == "__main__":
    unittest.main()