"""T155 `quote` 不可变与锚点等价：双语开关两态逐字对照（≥50 条引用）。"""

import unittest

from app import qa_service, repo
from core import anchor
from tests.translation_support import (
    BATCH_ID,
    CITATION_QUERIES,
    citation_papers,
    make_batch,
    seed_translation,
    workspace,
    write_service,
)

MIN_SAMPLES = 50


def _anchor_of(citation):
    return {
        "paper_id": citation["paper_id"],
        "page": citation["page"],
        "para": citation["para"],
        "quote": citation["quote"],
    }


def _sorted_verified(anchors):
    return sorted(
        [
            (
                item["paper_id"],
                item["page"],
                item["para"],
                item["quote"],
                item["verified"],
                item["label"],
            )
            for item in anchors
        ]
    )


class QuoteImmutableTests(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        self.batch = make_batch(BATCH_ID, citation_papers(paper_count=5, paragraphs_per_paper=16))

    def tearDown(self):
        self._ws.__exit__(None, None, None)

    def _run_all(self):
        results = []
        for query in CITATION_QUERIES:
            results.append(qa_service.ask(self.batch, query))
        return results

    def test_quotes_are_byte_identical_with_translation_on(self):
        write_service(offline=True, translation_enabled=False)
        disabled = self._run_all()
        before = [citation for result in disabled for citation in result["citations"]]
        self.assertGreaterEqual(len(before), MIN_SAMPLES)

        write_service(offline=True, translation_enabled=True)
        for citation in before:
            seed_translation(BATCH_ID, citation["quote"])
        enabled = self._run_all()
        after = [citation for result in enabled for citation in result["citations"]]
        self.assertEqual(len(after), len(before))

        translated = 0
        for old, new in zip(before, after):
            self.assertEqual(new["quote"], old["quote"])
            self.assertEqual(new["page"], old["page"])
            self.assertEqual(new["para"], old["para"])
            self.assertEqual(new["verified"], old["verified"])
            self.assertEqual(new["label"], old["label"])
            self.assertEqual(new["paper_id"], old["paper_id"])
            self.assertEqual(new["translation_status"], "ok")
            self.assertIsInstance(new["quote_translation"], str)
            self.assertTrue(new["quote_translation"])
            translated += 1
            lead = new["quote_translation"][:10]
            if lead:
                self.assertNotIn(lead, new["quote"])
        self.assertEqual(translated, len(before))
        self.assertGreaterEqual(translated, MIN_SAMPLES)

    def test_order_and_determination_unchanged(self):
        write_service(offline=True, translation_enabled=False)
        disabled = self._run_all()
        write_service(offline=True, translation_enabled=True)
        for result in disabled:
            seed_translation(BATCH_ID, result["citations"][0]["quote"]) if result["citations"] else None
        enabled = self._run_all()
        for old, new in zip(disabled, enabled):
            self.assertEqual(new["mode"], old["mode"])
            self.assertEqual(new["scope"]["determination"], old["scope"]["determination"])
            self.assertEqual(len(new["groups"]), len(old["groups"]))
            self.assertEqual(
                [(item["paper_id"], item["page"], item["para"]) for item in new["citations"]],
                [(item["paper_id"], item["page"], item["para"]) for item in old["citations"]],
            )

    def test_anchor_verify_all_diff_is_empty(self):
        write_service(offline=True, translation_enabled=False)
        disabled = self._run_all()
        write_service(offline=True, translation_enabled=True)
        enabled = self._run_all()
        context = repo.build_context(self.batch)

        old_anchors, _ = anchor.verify_all(
            [_anchor_of(citation) for result in disabled for citation in result["citations"]],
            context,
        )
        new_anchors, _ = anchor.verify_all(
            [_anchor_of(citation) for result in enabled for citation in result["citations"]],
            context,
        )
        self.assertEqual(_sorted_verified(old_anchors), _sorted_verified(new_anchors))
        self.assertTrue(old_anchors)
        self.assertTrue(all(item["verified"] for item in new_anchors))

    def test_translation_never_enters_quote_or_passage(self):
        write_service(offline=True, translation_enabled=True)
        baseline = qa_service.ask(self.batch, "method")
        self.assertTrue(baseline["citations"])
        for citation in baseline["citations"]:
            seed_translation(BATCH_ID, citation["quote"])
        result = qa_service.ask(self.batch, "method")
        for citation in result["citations"]:
            self.assertEqual(citation["translation_status"], "ok")
            self.assertIsInstance(citation["quote_translation"], str)
            passage = qa_service.get_passage(
                self.batch, citation["paper_id"], citation["page"], citation["para"]
            )
            # Quotes may be clipped to the shared multi-paper budget; the original
            # passage must contain that exact evidence, not the generated translation.
            self.assertIn(citation["quote"], passage["text"])
            self.assertNotEqual(passage["text"], citation["quote_translation"])


if __name__ == "__main__":
    unittest.main()
