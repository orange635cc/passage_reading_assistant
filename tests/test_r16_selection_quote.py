"""r16 3.4：选区引用后端校验与注入（临时工作区、零真实网络）。"""

import os
import shutil
import tempfile
import unittest
from unittest import mock

import app.agent_service as agent_service
import app.qa_service as qa_service
import tests.translation_support as support
from infra import llm_client
from infra.errors import AppError
from infra.store import init_workspace, paths
from web import handler


def _quote(paper_id="P1", page=1, para=1, quote="The method uses a transformer.", **extra):
    payload = {"paper_id": paper_id, "page": page, "para": para, "quote": quote}
    payload.update(extra)
    return payload


class R16SelectionQuoteTests(unittest.TestCase):
    def setUp(self):
        self._old_dir = paths._DATA_DIR
        self.tmp = tempfile.mkdtemp(prefix="r16_sq_")
        paths._DATA_DIR = self.tmp
        init_workspace(self.tmp)
        support.reset_runtime()
        support.write_service(offline=True)
        self.batch = support.make_batch(
            support.BATCH_ID,
            [
                {
                    "paper_id": "P1",
                    "title": "Paper 1",
                    "paragraphs": [
                        support.paragraph("The method uses a transformer.", 1, 1),
                        support.paragraph("Results show a clear gain.", 1, 2),
                    ],
                    "page_count": 2,
                },
                {
                    "paper_id": "P2",
                    "title": "Paper 2",
                    "paragraphs": [support.paragraph("Another paper.", 1, 1)],
                    "page_count": 1,
                },
            ],
        )
        self.batch["papers"][1]["status"] = "failed"

    def tearDown(self):
        support.reset_runtime()
        paths._DATA_DIR = self._old_dir
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_para_verified_quote_is_echoed(self):
        result = qa_service.ask(
            self.batch,
            "method",
            paper_ids=["P1"],
            selection_quotes=[_quote()],
        )
        self.assertIn("selection_quotes", result)
        item = result["selection_quotes"][0]
        self.assertTrue(item["verified"])
        self.assertEqual(item["paper_id"], "P1")
        self.assertEqual(item["page"], 1)
        self.assertEqual(item["para"], 1)
        self.assertEqual(item["quote"], "The method uses a transformer.")
        for key in ("file_name", "path", "credential", "sha256"):
            self.assertNotIn(key, item)

    def test_para_none_accepted_but_not_verified(self):
        result = qa_service.ask(
            self.batch,
            "method",
            paper_ids=["P1"],
            selection_quotes=[_quote(para=None)],
        )
        item = result["selection_quotes"][0]
        self.assertFalse(item["verified"])
        self.assertNotIn("rejected_reason", item)
        self.assertIn("第 1 页", item["label"])

    def test_para_mismatch_rejected_with_reason(self):
        result = qa_service.ask(
            self.batch,
            "method",
            paper_ids=["P1"],
            selection_quotes=[_quote(para=9)],
        )
        item = result["selection_quotes"][0]
        self.assertFalse(item["verified"])
        self.assertEqual(item["rejected_reason"], "para_mismatch")

    def test_page_out_of_range_rejected_with_reason(self):
        result = qa_service.ask(
            self.batch,
            "method",
            paper_ids=["P1"],
            selection_quotes=[_quote(page=9)],
        )
        item = result["selection_quotes"][0]
        self.assertFalse(item["verified"])
        self.assertEqual(item["rejected_reason"], "page_out_of_range")

    def test_unreadable_paper_blocks_question(self):
        with self.assertRaises(AppError) as ctx:
            qa_service.ask(
                self.batch,
                "method",
                paper_ids=["P1"],
                selection_quotes=[_quote(paper_id="P2")],
            )
        self.assertEqual(ctx.exception.code, "E_PAPER_NOT_READY")

    def test_more_than_three_quotes_rejected(self):
        quotes = [_quote() for _ in range(4)]
        with self.assertRaises(AppError) as ctx:
            qa_service.ask(self.batch, "method", paper_ids=["P1"], selection_quotes=quotes)
        self.assertEqual(ctx.exception.code, "E_FIELD_INVALID")
        self.assertEqual(ctx.exception.detail, {"sub": "quotes"})

    def test_quote_length_limits(self):
        with self.assertRaises(AppError) as ctx:
            qa_service.ask(
                self.batch,
                "method",
                paper_ids=["P1"],
                selection_quotes=[_quote(quote="x" * 201)],
            )
        self.assertEqual(ctx.exception.code, "E_FIELD_INVALID")

    def test_offline_never_calls_model_but_echoes_quote(self):
        with mock.patch.object(
            llm_client, "complete", side_effect=AssertionError("离线不得调用模型")
        ) as complete:
            result = qa_service.ask(
                self.batch,
                "method",
                paper_ids=["P1"],
                selection_quotes=[_quote()],
            )
        self.assertEqual(complete.call_count, 0)
        self.assertTrue(result["selection_quotes"][0]["verified"])

    def test_agent_rag_passes_quotes_only_to_qa(self):
        payload = {
            "degraded": False,
            "mode": "retrieval",
            "scope": {"determination": "hit", "papers": ["P1"], "pages_searched": 2},
            "groups": [],
            "points": [],
            "citations": [],
            "notice": "",
            "record_id": None,
        }
        quotes = [_quote()]
        with mock.patch.object(qa_service, "ask", return_value=payload) as ask:
            agent_service.dispatch_agent(
                support.BATCH_ID,
                text="这篇论文的方法是什么？",
                paper_ids=["P1"],
                trigger_source="api",
                quotes=quotes,
            )
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(ask.call_args.kwargs.get("selection_quotes"), quotes)

    def test_metadata_route_ignores_quotes(self):
        with mock.patch.object(qa_service, "ask") as ask:
            result = agent_service.dispatch_agent(
                support.BATCH_ID,
                text="",
                action="metadata_query",
                paper_ids=["P1"],
                trigger_source="api",
                quotes=[_quote()],
            )
        self.assertEqual(result.get("route"), "metadata_query")
        self.assertEqual(ask.call_count, 0)

    def test_handler_rejects_illegal_quotes(self):
        cases = [
            {"quotes": "bad"},
            {"quotes": [_quote() for _ in range(4)]},
            {"quotes": [_quote(page=0)]},
            {"quotes": [_quote(page=True)]},
            {"quotes": [_quote(para=0)]},
            {"quotes": [_quote(quote="")]},
            {"quotes": [_quote(quote="x" * 201)]},
        ]
        for extra in cases:
            body = {"batch_id": support.BATCH_ID, "text": "method"}
            body.update(extra)
            with self.assertRaises(AppError) as ctx:
                handler.ApiHandler.api_agent(None, {}, body, {})
            self.assertEqual(ctx.exception.code, "E_FIELD_INVALID", extra)
            self.assertEqual(ctx.exception.detail, {"sub": "quotes"}, extra)

    def test_handler_does_not_require_quotes(self):
        with mock.patch.object(agent_service, "dispatch_agent", return_value={"status": "success"}) as dispatch:
            handler.ApiHandler.api_agent(
                None, {}, {"batch_id": support.BATCH_ID, "text": "method"}, {}
            )
        self.assertIsNone(dispatch.call_args.kwargs.get("quotes"))


if __name__ == "__main__":
    unittest.main()