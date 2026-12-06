"""T154 离线零外发专项：三种门控变体均不发起网络请求、不落缓存。"""

import os
import unittest
from unittest import mock

from app import card_service, compare_service, qa_service, repo, translate_service
from infra.store import paths
from tests.translation_support import (
    citation_papers,
    make_batch,
    workspace,
    write_model,
    write_service,
)

QUERY = "method dataset metric conclusion"

VARIANTS = (
    ("offline", {"offline": True, "model": None, "ok": None}, "offline"),
    ("no_model", {"offline": False, "model": None, "ok": None}, "model_unavailable"),
    ("failed_test", {"offline": False, "model": "http://127.0.0.1:9/v1", "ok": False}, "model_unavailable"),
)


def _papers():
    return citation_papers(paper_count=2, paragraphs_per_paper=16)


class OfflineZeroOutboundTests(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()

    def tearDown(self):
        self._ws.__exit__(None, None, None)

    def test_three_gate_variants_send_nothing(self):
        for index, (name, cfg, reason) in enumerate(VARIANTS):
            with self.subTest(variant=name):
                bid = "b_2026111912000{0}_v{0}00".format(index)
                batch = make_batch(bid, _papers())

                write_service(offline=True, translation_enabled=False)
                baseline = qa_service.ask(batch, QUERY)
                baseline_count = len(baseline["citations"])
                self.assertGreaterEqual(baseline_count, 1)

                write_service(offline=cfg["offline"], translation_enabled=True)
                if cfg["model"]:
                    write_model(address=cfg["model"], credential="secret", model="default",
                                last_test_ok=cfg["ok"])
                gate = translate_service.availability()
                self.assertTrue(gate["enabled"])
                self.assertFalse(gate["available"])
                self.assertEqual(gate["degraded_reason"], reason)

                with mock.patch("infra.llm_client.translate") as translate_call, mock.patch(
                    "infra.llm_client.complete"
                ) as complete_call, mock.patch("urllib.request.urlopen") as urlopen:
                    result = qa_service.ask(batch, QUERY)
                    card = card_service.generate_card(batch, "P1")
                    table = compare_service.generate_table(batch, ["P1", "P2"])

                self.assertEqual(translate_call.call_count, 0)
                self.assertEqual(complete_call.call_count, 0)
                self.assertEqual(urlopen.call_count, 0)
                self.assertFalse(os.path.isdir(paths.translations_dir(bid)))

                self.assertEqual(len(result["citations"]), baseline_count)
                self.assertEqual(
                    [(item["paper_id"], item["page"], item["para"]) for item in result["citations"]],
                    [
                        (item["paper_id"], item["page"], item["para"])
                        for item in baseline["citations"]
                    ],
                )
                self.assertEqual(result["translation_summary"]["ok"], 0)
                self.assertEqual(result["translation_summary"]["degraded_reason"], reason)
                statuses = {item["translation"]["status"] for item in result["points"]}
                self.assertTrue(statuses <= {"skipped", "pending"})
                for citation in result["citations"]:
                    self.assertIn(citation["translation_status"], ("skipped", "pending"))
                    self.assertIsNone(citation["quote_translation"])

                card_statuses = {
                    item.get("translation", {}).get("status")
                    for section in card["sections"]
                    for item in section["items"]
                }
                self.assertTrue(card_statuses <= {"skipped", "pending", None})
                self.assertEqual(card["translation_summary"]["ok"], 0)

                table_statuses = {
                    cell.get("translation", {}).get("status")
                    for columns in table["cells"].values()
                    for cell in columns.values()
                }
                self.assertTrue(table_statuses <= {"skipped", "pending", None})
                self.assertEqual(table["translation_summary"]["ok"], 0)

    def test_control_available_still_sends_nothing_during_plan(self):
        bid = "b_20261119120003_ctrl"
        batch = make_batch(bid, _papers())
        write_service(offline=False, translation_enabled=True)
        write_model(address="http://127.0.0.1:9/v1", credential="secret", model="default",
                    last_test_ok=True)
        gate = translate_service.availability()
        self.assertTrue(gate["available"])
        self.assertIsNone(gate["degraded_reason"])
        with mock.patch("infra.llm_client.translate") as translate_call, mock.patch(
            "urllib.request.urlopen"
        ) as urlopen:
            result = qa_service.ask(batch, QUERY, mode="retrieval")
        self.assertEqual(translate_call.call_count, 0)
        self.assertEqual(urlopen.call_count, 0)
        self.assertIsNone(result["translation_summary"]["degraded_reason"])
        self.assertEqual(result["translation_summary"]["ok"], 0)
        self.assertFalse(os.path.isdir(paths.translations_dir(bid)))

    def test_degraded_reason_appears_only_in_summary(self):
        bid = "b_20261119120004_scop"
        batch = make_batch(bid, _papers())
        write_service(offline=True, translation_enabled=True)
        result = qa_service.ask(batch, QUERY)
        summary = result["translation_summary"]
        self.assertEqual(summary["degraded_reason"], "offline")
        self.assertEqual(
            [key for key in result if key == "translation_summary"], ["translation_summary"]
        )
        for point in result["points"]:
            self.assertNotIn("degraded_reason", point.get("translation") or {})
        for citation in result["citations"]:
            self.assertNotIn("degraded_reason", citation["translation_meta"])

    def test_disabled_gate_produces_no_summary_or_cache(self):
        bid = "b_20261119120005_disa"
        batch = make_batch(bid, _papers())
        write_service(offline=True, translation_enabled=False)
        with mock.patch("infra.llm_client.translate") as translate_call:
            result = qa_service.ask(batch, QUERY)
        self.assertEqual(translate_call.call_count, 0)
        self.assertIsNone(result.get("translation_summary"))
        for citation in result["citations"]:
            self.assertNotIn("translation_status", citation)
        self.assertFalse(os.path.isdir(paths.translations_dir(bid)))
        self.assertEqual(repo.translation_cache_stats()["entries"], 0)


if __name__ == "__main__":
    unittest.main()