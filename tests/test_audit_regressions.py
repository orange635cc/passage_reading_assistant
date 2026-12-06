"""Real workflow regressions found during the full project audit."""
import tempfile
import threading
import unittest
from unittest import mock

from app import agent_tools, agent_service, batch_service, meta_service, meta_enrich_service, repo, qa_service, compare_service
from infra import llm_client
from infra.writer import Writer
from infra.errors import AppError
from infra.store import init_workspace, paths


class MetadataRegressions(unittest.TestCase):
    def setUp(self):
        self.old_dir = paths._DATA_DIR
        self.tmp = tempfile.TemporaryDirectory()
        init_workspace(self.tmp.name)
        self.batch = batch_service.create_batch("audit")
        self.bid = self.batch["batch_id"]
        self.batch["papers"] = [
            {"paper_id": pid, "title": "Old " + pid, "status": "readable", "version": 1}
            for pid in ("P1", "P2")
        ]
        repo.save_batch(self.batch)
        for pid in ("P1", "P2"):
            repo.save_paper(self.bid, pid, {"paper_id": pid, "status": "readable", "meta": {
                "title": "Old " + pid, "authors": ["Yue Yang"], "year": 2024,
                "venue": "CVPR", "sources": {}, "conflicts": []}})

    def tearDown(self):
        paths._DATA_DIR = self.old_dir
        self.tmp.cleanup()

    def test_url_digits_are_not_publication_year(self):
        self.assertEqual(meta_service._extract_year("yueyang1996.github.io/holodeck/"), meta_service.UNKNOWN)
        self.assertEqual(meta_service._extract_year("https://example.com/1996/ CVPR 2024"), 2024)

    def test_author_filter_is_case_insensitive(self):
        self.assertEqual(meta_service.query_metadata(self.batch, {"author": "yue yang"})["total"], 2)

    def test_metadata_tool_respects_selected_papers(self):
        result, _ = agent_tools.dispatch_tool("metadata_query", self.bid, {"paper_ids": ["P2"]})
        self.assertEqual([item["paper_id"] for item in result["items"]], ["P2"])
        self.assertEqual(result["total"], 1)

    def test_tool_failure_keeps_trace_record(self):
        with self.assertRaises(AppError) as caught:
            agent_tools.dispatch_tool("metadata_query", self.bid, {"year": "invalid"})
        self.assertEqual(caught.exception.tool_call["tool"], "metadata_query")
        self.assertEqual(caught.exception.tool_call["error"], "E_FIELD_INVALID")

    def test_metadata_edit_refreshes_batch_title_and_records_old_value(self):
        with mock.patch.object(repo, "append_record") as record:
            meta_service.update_metadata(self.batch, "P1", {"title": "Correct title"})
        self.assertEqual(repo.load_batch(self.bid)["papers"][0]["title"], "Correct title")
        self.assertEqual(record.call_args.args[1]["old_value"], "Old P1")

    def test_metadata_rejects_non_string_authors_and_boolean_year(self):
        for fields in ({"authors": [None, {"name": "x"}]}, {"year": True}):
            with self.subTest(fields=fields), self.assertRaises(AppError):
                meta_service.update_metadata(self.batch, "P1", fields)

    def test_multi_paper_qa_reserves_space_for_each_paper(self):
        self.batch["papers"] = [{"paper_id": "P" + str(i), "title": str(i), "status": "readable", "pages": 1} for i in range(1, 6)]
        repo.save_batch(self.batch)
        for paper in self.batch["papers"]:
            repo.save_paragraphs(self.bid, paper["paper_id"], [
                {"page": 1, "para": i, "text": "The dataset data corpus benchmark sample contains training examples. " * 20}
                for i in range(1, 8)], 1)
        result = qa_service.ask(self.batch, "使用了什么数据集？", mode="retrieval")
        self.assertEqual(len(result["groups"]), 5)
        self.assertLessEqual(sum(len(c["quote"]) for c in result["citations"]), 800)

    def test_compare_uses_conclusion_body_and_export_keeps_citations(self):
        for paper in self.batch["papers"]:
            paper["pages"] = 1
            repo.save_paragraphs(self.bid, paper["paper_id"], [
                {"page": 1, "para": 1, "text": "5. Conclusion"},
                {"page": 1, "para": 2, "text": "Our conclusion is that this method improves results | accuracy."}], 1)
        repo.save_batch(self.batch)
        table = compare_service.generate_table(self.batch, ["P1", "P2"])
        self.assertNotEqual(table["cells"]["conclusion"]["P1"]["text"], "5. Conclusion")
        exported = compare_service.export_table(self.bid, table["table_id"])
        self.assertIn("第 1 页", exported)
        self.assertIn("\\|", exported)

    def test_explicit_nonexistent_page_returns_no_evidence(self):
        for paper in self.batch["papers"]:
            paper["pages"] = 1
            repo.save_paragraphs(self.bid, paper["paper_id"], [{"page": 1, "para": 1,
                "text": "The dataset data benchmark sample corpus is evaluated in experiments."}], 1)
        result = qa_service.ask(self.batch, "P1 第999页用了什么数据集？", paper_ids=["P1"], mode="retrieval")
        self.assertEqual(result["scope"]["determination"], "out_of_scope")

    def test_enrichment_cannot_overwrite_a_concurrent_user_correction(self):
        def model_response(*args):
            meta_service.update_metadata(self.batch, "P1", {"title": "User correction"})
            return '{"title":"Model title"}'
        subset = dict(self.batch, papers=self.batch["papers"][:1])
        with mock.patch.object(meta_enrich_service, "_gate", return_value={"ok": True}), mock.patch.object(llm_client, "complete", side_effect=model_response):
            meta_enrich_service.ensure_batch_enriched(subset)
        self.assertEqual(repo.load_paper(self.bid, "P1")["meta"]["title"], "User correction")

    def test_pdf_properties_supply_full_authors_without_treating_creation_date_as_year(self):
        from tests.fixtures.make_fixtures import _build_pdf
        from app import source_service
        pdf = _build_pdf({1: b"<< /Type /Catalog >>", 2: b"<< /Title (Full title) /Author (Wei Deng; Mengshi Qi) /Subject (IEEE Conference on Computer Vision and Pattern Recognition) /CreationDate (D:19960101) >>"}, trailer_extra=b"/Info 2 0 R")
        props = meta_service.extract_file_properties(pdf)
        self.assertEqual(props["authors"], ["Wei Deng", "Mengshi Qi"])
        self.assertEqual(props["venue"], "CVPR")
        self.assertNotIn("year", props)
        source_service.save_source(self.bid, "P1", pdf)
        result = meta_service.query_metadata(self.batch, {"author": "wei deng"})
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["meta"]["sources"]["authors"], "auto_fileprop")

    def test_filename_paper_name_is_not_misidentified_as_publisher(self):
        self.assertEqual(meta_enrich_service.parse_filename_hint("SAGE_Scalable_Agentic_CVPR_2026_paper.pdf")["venue"], "CVPR")

    def test_agent_lost_background_task_has_terminal_trace(self):
        session = agent_service.AgentSession(self.bid)
        session.task_id = "missing"
        with mock.patch.object(agent_service.tasks, "get_task", return_value=None), mock.patch.object(agent_service.trace_store, "update_trace") as update:
            thread = session._spawn_background_poll("paper-reading", None, ["P1"], {})
            thread.join(2)
            self.assertFalse(thread.is_alive())
            self.assertEqual(update.call_args.args[1]["status"], "failed")


class ClientAndWriterRegressions(unittest.TestCase):
    def test_html_and_empty_model_responses_are_not_success(self):
        for body in ("<html>Not an API</html>", '{}', '{"choices":[{"message":{"content":null}}]}'):
            with self.subTest(body=body), self.assertRaises(AppError):
                llm_client._parse_response(body)

    def test_invalid_or_masked_endpoint_is_rejected(self):
        for address in ("htt****.com", "file:///tmp/key", "https://api.*.com"):
            with self.subTest(address=address), self.assertRaises(AppError):
                llm_client.validate_address(address)

    def test_writer_timeout_does_not_masquerade_as_success(self):
        writer = Writer()
        gate = threading.Event()
        try:
            item = writer.submit(lambda: gate.wait(2))
            with self.assertRaises(AppError) as caught:
                writer.wait(item, timeout=0.001)
            self.assertEqual(caught.exception.code, "E_TIMEOUT")
        finally:
            gate.set()
            writer.shutdown()
        with self.assertRaises(AppError):
            writer.submit(lambda: None)


if __name__ == "__main__":
    unittest.main()
