"""T156 引用条数不减少三态回归：failed / timeout / quota_exceeded。"""

import unittest

from app import qa_service, repo
from core.translation import text as ttext
from tests.translation_support import (
    BATCH_ID,
    citation_papers,
    make_batch,
    seed_translation,
    workspace,
    write_service,
)

QUERY = "method"


def _shape(result):
    return {
        "mode": result["mode"],
        "determination": result["scope"]["determination"],
        "groups": [len(group["points"]) for group in result["groups"]],
        "notice": result["notice"],
        "citations": [
            (item["paper_id"], item["page"], item["para"], item["quote"])
            for item in result["citations"]
        ],
    }


class CitationParityTests(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        self.batch = make_batch(BATCH_ID, citation_papers(paper_count=2, paragraphs_per_paper=16))
        write_service(offline=True, translation_enabled=False)
        self.baseline = qa_service.ask(self.batch, QUERY)
        self.quotes = [item["quote"] for item in self.baseline["citations"]]
        self.assertGreaterEqual(len(self.quotes), 4)

    def tearDown(self):
        self._ws.__exit__(None, None, None)

    def _enable(self):
        write_service(offline=True, translation_enabled=True)

    def test_failed_state_keeps_every_citation(self):
        for quote in self.quotes:
            seed_translation(BATCH_ID, quote, status="failed")
        self._enable()
        result = qa_service.ask(self.batch, QUERY)
        self.assertEqual(len(result["citations"]), len(self.baseline["citations"]))
        self.assertEqual(_shape(result)["citations"], _shape(self.baseline)["citations"])
        self.assertEqual(result["mode"], self.baseline["mode"])
        self.assertEqual(result["scope"]["determination"], self.baseline["scope"]["determination"])
        for citation in result["citations"]:
            self.assertEqual(citation["translation_status"], "failed")
            self.assertIsNone(citation["quote_translation"])
            self.assertNotEqual(citation["translation_status"], "")
            self.assertIn("chars", citation["translation_meta"])
        self.assertEqual(result["translation_summary"]["failed"], len(self.quotes) * 2)
        self.assertEqual(result["translation_summary"]["ok"], 0)

    def test_timeout_state_keeps_every_citation(self):
        for quote in self.quotes:
            seed_translation(BATCH_ID, quote, status="timeout")
        self._enable()
        result = qa_service.ask(self.batch, QUERY)
        self.assertEqual(len(result["citations"]), len(self.baseline["citations"]))
        self.assertEqual(_shape(result)["citations"], _shape(self.baseline)["citations"])
        self.assertEqual(result["scope"]["determination"], self.baseline["scope"]["determination"])
        for citation in result["citations"]:
            self.assertEqual(citation["translation_status"], "timeout")
            self.assertIsNone(citation["quote_translation"])
            self.assertNotEqual(citation["translation_status"], "")
        self.assertEqual(result["translation_summary"]["timeout"], len(self.quotes) * 2)
        self.assertEqual(result["translation_summary"]["ok"], 0)

    def test_quota_state_keeps_every_citation(self):
        long_text = "配额译文" + "该段描述了研究方法与实验数据，并给出稳定的结论。" * 20
        long_text = long_text[:300]
        for quote in self.quotes:
            seed_translation(BATCH_ID, quote, text=long_text)
        self._enable()
        result = qa_service.ask(self.batch, QUERY)
        self.assertEqual(len(result["citations"]), len(self.baseline["citations"]))
        self.assertEqual(_shape(result)["citations"], _shape(self.baseline)["citations"])
        statuses = [item["translation_status"] for item in result["citations"]]
        self.assertIn("quota_exceeded", statuses)
        self.assertNotIn("absent", statuses)
        self.assertNotIn("pending", statuses)
        self.assertEqual(
            statuses.count("quota_exceeded"),
            result["translation_summary"]["quota_exceeded"] - sum(
                1
                for point in result["points"]
                if (point.get("translation") or {}).get("status") == "quota_exceeded"
            ),
        )
        for citation in result["citations"]:
            if citation["translation_status"] == "quota_exceeded":
                self.assertIsNone(citation["quote_translation"])
                self.assertEqual(citation["translation_meta"]["chars"], 0)
            else:
                self.assertEqual(citation["translation_status"], "ok")
                self.assertTrue(citation["quote_translation"])

    def test_all_translated_positions_are_preserved_in_order(self):
        for index, quote in enumerate(self.quotes):
            seed_translation(BATCH_ID, quote, status="ok" if index % 2 == 0 else "failed")
        self._enable()
        result = qa_service.ask(self.batch, QUERY)
        self.assertEqual(
            [(item["paper_id"], item["page"], item["para"]) for item in result["citations"]],
            [(item["paper_id"], item["page"], item["para"]) for item in self.baseline["citations"]],
        )
        self.assertEqual(
            [item["translation_status"] for item in result["citations"]],
            ["ok" if index % 2 == 0 else "failed" for index in range(len(self.quotes))],
        )

    def test_failure_is_not_persisted_as_success(self):
        for quote in self.quotes:
            seed_translation(BATCH_ID, quote, status="failed")
        self._enable()
        qa_service.ask(self.batch, QUERY)
        for quote in self.quotes:
            value = ttext.text_hash(quote)
            bucket = ttext.bucket_of(value)
            entry = repo.load_translation_shard(BATCH_ID, bucket)["entries"][value]
            self.assertEqual(entry["status"], "failed")

    def test_answer_body_survives_all_citation_failures(self):
        for quote in self.quotes:
            seed_translation(BATCH_ID, quote, status="failed")
        self._enable()
        result = qa_service.ask(self.batch, QUERY)
        self.assertEqual([len(group["points"]) for group in result["groups"]],
                         [len(group["points"]) for group in self.baseline["groups"]])
        for group in result["groups"]:
            for point in group["points"]:
                self.assertEqual(point["kind"], "quote")
                self.assertTrue(point["text"])
                self.assertTrue(point["citations"])
        self.assertFalse(result["degraded"])


if __name__ == "__main__":
    unittest.main()