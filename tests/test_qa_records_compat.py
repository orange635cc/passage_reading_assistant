"""T93 问答记录增量字段的向后兼容读取。"""

import unittest

from app import qa_service


class QARecordDefaultsTests(unittest.TestCase):
    def test_old_record_gets_defaults(self):
        record = {"question": "旧问题", "scope_papers": ["P1", "P2"], "prompt_chars": 0}
        out = qa_service._record_with_defaults(record)
        self.assertIsNone(out["q_lang"])
        self.assertEqual(out["answer_lang"], "zh")
        self.assertEqual(out["hit_mode_by_paper"], {"P1": "same_lang", "P2": "same_lang"})
        self.assertEqual(out["outbound"], {"assist_chars": 0, "enhance_chars": 0})
        self.assertIsNone(out["bridge_source"])
        self.assertIsNone(out["degraded_reason"])
        self.assertIsNone(out["lexicon_version"])
        self.assertIsNone(out["enhance"])
        self.assertEqual(out["prompt_chars"], 0)

    def test_existing_values_are_kept(self):
        record = {
            "q_lang": "en",
            "answer_lang": "zh",
            "hit_mode_by_paper": {"P1": "lexicon"},
            "outbound": {"assist_chars": 12, "enhance_chars": 34},
            "lexicon_version": 3,
            "enhance": {"used": True, "ok": True},
        }
        out = qa_service._record_with_defaults(record)
        self.assertEqual(out["q_lang"], "en")
        self.assertEqual(out["answer_lang"], "zh")
        self.assertEqual(out["hit_mode_by_paper"], {"P1": "lexicon"})
        self.assertEqual(out["outbound"], {"assist_chars": 12, "enhance_chars": 34})
        self.assertEqual(out["lexicon_version"], 3)
        self.assertEqual(out["enhance"], {"used": True, "ok": True})

    def test_answer_lang_falls_back_to_q_lang(self):
        out = qa_service._record_with_defaults({"q_lang": "en"})
        self.assertEqual(out["answer_lang"], "en")

    def test_source_record_is_not_mutated(self):
        record = {"question": "q", "scope_papers": ["P1"]}
        qa_service._record_with_defaults(record)
        self.assertNotIn("answer_lang", record)
        self.assertNotIn("outbound", record)


if __name__ == "__main__":
    unittest.main()