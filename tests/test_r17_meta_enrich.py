"""r17 组 0/1/2：元数据增强识别（模型抽取 + 文件名 + 首页兜底 + 懒补齐）。

unittest 零依赖、临时数据目录、mock 模型网关；绝不写真实 data/，零网络。
"""

import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from app import config_service, meta_enrich_service as service, repo
from infra import llm_client
from infra.store import paths

BID = "b_20261203113253_b77e"

_MODEL_OK = (
    '{"title":"ModelTitle","authors":["Deng","Wang"],"year":2025,'
    '"venue":"CVPR","doi":"10.1109/ABC.2025.001"}'
)


def _paragraphs():
    return [
        {
            "page": 1,
            "para": 1,
            "text": "A Study of Tree Search\nAuthors: Home Author\nPublished in Journal 2024\n"
            "doi:10.1000/home.001",
        },
        {"page": 2, "para": 1, "text": "Body paragraph without metadata."},
    ]


class MetaEnrichTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self._prev = paths._DATA_DIR
        paths.set_data_dir(self._dir.name)
        self._cfg = mock.patch.object(
            config_service,
            "model_config_internal",
            return_value={
                "enabled": True,
                "offline": False,
                "address": "http://127.0.0.1/chat",
                "credential": "SECRET-TOKEN",
                "model": "m",
            },
        )
        self._cfg.start()
        self.addCleanup(self._cfg.stop)

    def tearDown(self):
        if self._prev:
            paths.set_data_dir(self._prev)
        else:
            paths._DATA_DIR = None
        self._dir.cleanup()

    def _batch(self, papers):
        batch = {"batch_id": BID, "papers": papers}
        repo.save_batch(batch)
        return batch

    def _paper(self, pid="P1", status="readable", file_name="Deng 等 - 2025 - T.pdf",
               meta=None, paragraphs=None):
        repo.save_paper(
            BID,
            pid,
            {"paper_id": pid, "status": status, "file_name": file_name, "meta": meta or {}},
        )
        if paragraphs is not None:
            repo.save_paragraphs(BID, pid, paragraphs, 1)
        return {"paper_id": pid, "status": status, "file_name": file_name}

    # ---- 门控 ----
    def test_gate_true_when_constant_and_model_enabled(self):
        self.assertTrue(service._gate()["ok"])

    def test_gate_false_when_constant_disabled(self):
        with mock.patch.object(service, "META_AI_EXTRACT_ENABLED", False):
            gate = service._gate()
            self.assertFalse(gate["ok"])
            self.assertEqual(gate["reason"], "disabled_by_constant")

    def test_gate_false_when_model_disabled(self):
        with mock.patch.object(
            config_service, "model_config_internal", return_value={"enabled": False}
        ):
            gate = service._gate()
            self.assertFalse(gate["ok"])
            self.assertEqual(gate["reason"], "model_unavailable")

    # ---- 外发 prompt ----
    def test_build_model_prompt_keeps_head_and_tail_within_budget(self):
        long_text = "\n".join("段落%03d " % i + "x" * 100 for i in range(80))
        paragraphs = [{"page": 1, "para": 1, "text": long_text}]
        instruction, head, tail = service.build_model_prompt(paragraphs)
        self.assertTrue(instruction)
        self.assertTrue(head)
        self.assertTrue(tail)
        self.assertEqual(head, long_text[: len(head)])
        self.assertEqual(tail, long_text[-len(tail):])
        self.assertLessEqual(len(head), service.META_HEAD_CHARS)
        self.assertLessEqual(len(tail), service.META_TAIL_CHARS)
        self.assertLessEqual(
            len(instruction) + len(head) + len(tail), llm_client.MAX_PROMPT_CHARS
        )

    def test_build_model_prompt_short_text_no_duplicate(self):
        short = "Only a short body."
        instruction, head, tail = service.build_model_prompt(
            [{"page": 1, "para": 1, "text": short}]
        )
        self.assertEqual(head, short)
        self.assertEqual(tail, "")

    # ---- 模型返回解析 ----
    def test_parse_model_payload_valid_json(self):
        meta = service.parse_model_payload(_MODEL_OK)
        self.assertEqual(meta["title"], "ModelTitle")
        self.assertEqual(meta["authors"], ["Deng", "Wang"])
        self.assertEqual(meta["year"], 2025)
        self.assertEqual(meta["venue"], "CVPR")
        self.assertEqual(meta["doi"], "10.1109/ABC.2025.001")

    def test_parse_model_payload_drops_bad_year_and_doi(self):
        raw = '{"title":"T","year":1800,"doi":"not-a-doi"}'
        meta = service.parse_model_payload(raw)
        self.assertNotIn("year", meta)
        self.assertNotIn("doi", meta)

    def test_parse_model_payload_non_json_returns_none(self):
        self.assertIsNone(service.parse_model_payload("sorry, no json here"))

    def test_parse_model_payload_balanced_fragment(self):
        raw = 'prefix noise {"title":"Frag","year":2023} trailing noise'
        meta = service.parse_model_payload(raw)
        self.assertEqual(meta["title"], "Frag")
        self.assertEqual(meta["year"], 2023)

    def test_parse_model_payload_empty_returns_none(self):
        self.assertIsNone(service.parse_model_payload('{"title":"","year":null}'))

    # ---- 文件名线索 ----
    def test_filename_zotero_three_segments(self):
        hint = service.parse_filename_hint("Deng 等 - 2025 - Global-Local Tree Search.pdf")
        self.assertEqual(hint.get("authors"), ["Deng"])
        self.assertEqual(hint.get("year"), 2025)
        self.assertEqual(hint.get("title"), "Global-Local Tree Search")
        self.assertNotIn("doi", hint)

    def test_filename_multi_authors_and_inner_dash_title(self):
        hint = service.parse_filename_hint("Deng, Wang, Li 等 - 2024 - A - B Study.pdf")
        self.assertEqual(hint.get("authors"), ["Deng", "Wang", "Li"])
        self.assertEqual(hint.get("year"), 2024)
        self.assertEqual(hint.get("title"), "A - B Study")

    def test_filename_title_year_only_is_not_author(self):
        hint = service.parse_filename_hint("Some Study - 2020.pdf")
        self.assertEqual(hint.get("title"), "Some Study")
        self.assertEqual(hint.get("year"), 2020)
        self.assertNotIn("authors", hint)

    def test_filename_invalid_year_dropped(self):
        hint = service.parse_filename_hint("Deng 等 - 1800 - Old.pdf")
        self.assertNotIn("year", hint)

    def test_filename_underscore_only_whitelisted_venue(self):
        hint = service.parse_filename_hint("10.1109_CVPR_2024_Paper.pdf")
        self.assertEqual(hint.get("venue"), "CVPR")
        self.assertEqual(hint.get("year"), 2024)
        self.assertNotIn("title", hint)
        self.assertNotIn("authors", hint)
        self.assertNotIn("doi", hint)

    def test_filename_without_year(self):
        hint = service.parse_filename_hint("Deng 等 - A Study.pdf")
        self.assertEqual(hint.get("authors"), ["Deng"])
        self.assertEqual(hint.get("title"), "A Study")
        self.assertNotIn("year", hint)

    # ---- 合并与来源 ----
    def _homepage(self, **fields):
        base = {
            "title": "未识别",
            "authors": [],
            "year": "未识别",
            "venue": "未识别",
            "doi": "未识别",
            "sources": {},
            "conflicts": [],
        }
        base.update(fields)
        return base

    def test_merge_priority_model_over_filename_over_homepage(self):
        homepage = self._homepage(venue="HomeVenue")
        filename = {"venue": "FileVenue"}
        model = {"venue": "ModelVenue"}
        meta, sources, _conflicts = service.merge_fields(homepage, filename, model, {})
        self.assertEqual(meta["venue"], "ModelVenue")
        self.assertEqual(sources["venue"], "model")

    def test_merge_falls_back_to_filename_then_homepage(self):
        homepage = self._homepage(venue="HomeVenue")
        filename = {"title": "FileTitle"}
        meta, sources, _ = service.merge_fields(homepage, filename, {}, {})
        self.assertEqual(meta["title"], "FileTitle")
        self.assertEqual(sources["title"], "filename")
        self.assertEqual(meta["venue"], "HomeVenue")
        self.assertEqual(sources["venue"], "homepage")

    def test_merge_user_value_not_overwritten(self):
        homepage = self._homepage(title="HomeTitle")
        existing = {"title": "USER", "sources": {"title": "user"}}
        meta, sources, _ = service.merge_fields(
            homepage, {"title": "File"}, {"title": "Model"}, existing
        )
        self.assertEqual(meta["title"], "USER")
        self.assertEqual(sources["title"], "user")

    def test_merge_conflict_registered_when_auto_sources_differ(self):
        homepage = self._homepage(title="HomeTitle")
        filename = {"title": "FileTitle"}
        meta, sources, conflicts = service.merge_fields(homepage, filename, {}, {})
        self.assertEqual(meta["title"], "FileTitle")
        self.assertEqual(sources["title"], "filename")
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["field"], "title")
        self.assertTrue(conflicts[0]["needs_confirm"])
        self.assertIn("HomeTitle", conflicts[0]["values"])
        self.assertIn("FileTitle", conflicts[0]["values"])

    def test_merge_all_empty_is_unknown(self):
        meta, sources, _ = service.merge_fields(self._homepage(), {}, None, {})
        self.assertEqual(meta["title"], "未识别")
        self.assertEqual(meta["year"], "未识别")
        self.assertEqual(sources["title"], "未识别")

    # ---- 入库增强入口 ----
    def test_extract_and_enrich_model_path_marks_source_model(self):
        paragraphs = _paragraphs()
        paper = {"paper_id": "P1", "file_name": "Deng 等 - 2025 - T.pdf"}
        with mock.patch.object(llm_client, "complete", return_value=_MODEL_OK) as fake:
            meta = service.extract_and_enrich(
                {"batch_id": BID}, paper, paragraphs, paper["file_name"]
            )
            self.assertEqual(fake.call_count, 1)
        self.assertEqual(meta["title"], "ModelTitle")
        self.assertEqual(meta["sources"]["title"], "model")
        self.assertEqual(meta["year"], 2025)

    def test_extract_and_enrich_prompt_excludes_sensitive(self):
        paragraphs = _paragraphs()
        paper = {"paper_id": "P1", "file_name": "Deng 等 - 2025 - Secret.pdf"}
        with mock.patch.object(llm_client, "complete", return_value="{}") as fake:
            service.extract_and_enrich(
                {"batch_id": BID}, paper, paragraphs, paper["file_name"]
            )
            _cfg, instruction, snippets = fake.call_args.args
        prompt_text = str(instruction) + str(snippets)
        self.assertNotIn("Secret", prompt_text)
        self.assertNotIn(".pdf", prompt_text)
        self.assertNotIn("SECRET-TOKEN", prompt_text)

    def test_extract_and_enrich_degrades_on_app_error(self):
        from infra.errors import AppError

        paragraphs = _paragraphs()
        paper = {"paper_id": "P1", "file_name": "Deng 等 - 2025 - T.pdf"}
        with mock.patch.object(
            llm_client, "complete", side_effect=AppError("E_MODEL_UNAVAILABLE")
        ):
            meta = service.extract_and_enrich(
                {"batch_id": BID}, paper, paragraphs, paper["file_name"]
            )
        self.assertEqual(meta["sources"]["title"], "filename")
        self.assertEqual(meta["title"], "T")

    def test_extract_and_enrich_gate_off_zero_calls(self):
        paragraphs = _paragraphs()
        paper = {"paper_id": "P1", "file_name": "Deng 等 - 2025 - T.pdf"}
        with mock.patch.object(service, "META_AI_EXTRACT_ENABLED", False), mock.patch.object(
            llm_client, "complete"
        ) as fake:
            meta = service.extract_and_enrich(
                {"batch_id": BID}, paper, paragraphs, paper["file_name"]
            )
            self.assertEqual(fake.call_count, 0)
        self.assertEqual(meta["sources"]["title"], "auto_homepage")

    # ---- 懒补齐 ----
    def test_ensure_enriches_then_caches(self):
        paragraphs = _paragraphs()
        paper = self._paper("P1", file_name="Deng 等 - 2025 - T.pdf", paragraphs=paragraphs)
        batch = self._batch([paper])
        with mock.patch.object(llm_client, "complete", return_value=_MODEL_OK) as fake:
            service.ensure_batch_enriched(batch)
            self.assertEqual(fake.call_count, 1)
            detail = repo.load_paper(BID, "P1")
            self.assertTrue(detail["meta"]["ai_attempted"])
            self.assertEqual(detail["meta"]["enrich_status"], "ok")
            self.assertEqual(detail["meta"]["title"], "ModelTitle")
            service.ensure_batch_enriched(batch)
            self.assertEqual(fake.call_count, 1)

    def test_ensure_skips_when_gate_off(self):
        paragraphs = _paragraphs()
        paper = self._paper("P1", paragraphs=paragraphs)
        batch = self._batch([paper])
        with mock.patch.object(service, "META_AI_EXTRACT_ENABLED", False), mock.patch.object(
            llm_client, "complete"
        ) as fake:
            service.ensure_batch_enriched(batch)
            self.assertEqual(fake.call_count, 0)
        detail = repo.load_paper(BID, "P1")
        self.assertFalse(detail["meta"].get("ai_attempted"))
        self.assertEqual(detail["meta"]["enrich_status"], "skipped")

    def test_ensure_concurrent_single_attempt(self):
        paragraphs = _paragraphs()
        paper = self._paper("P1", paragraphs=paragraphs)
        batch = self._batch([paper])
        barrier = threading.Barrier(2)

        def slow_complete(*_args, **_kwargs):
            time.sleep(0.2)
            return _MODEL_OK

        def run():
            barrier.wait()
            service.ensure_batch_enriched(batch)

        with mock.patch.object(llm_client, "complete", side_effect=slow_complete) as fake:
            threads = [threading.Thread(target=run) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(fake.call_count, 1)

    def test_ensure_empty_model_result_still_ok(self):
        paragraphs = _paragraphs()
        paper = self._paper("P1", paragraphs=paragraphs)
        batch = self._batch([paper])
        with mock.patch.object(llm_client, "complete", return_value="{}"):
            service.ensure_batch_enriched(batch)
        detail = repo.load_paper(BID, "P1")
        self.assertTrue(detail["meta"]["ai_attempted"])
        self.assertEqual(detail["meta"]["enrich_status"], "ok")

    def test_ensure_does_not_touch_source_pdf(self):
        paper_dir = repo.paper_dir(BID, "P1")
        os.makedirs(paper_dir, exist_ok=True)
        source_path = os.path.join(paper_dir, "source.pdf")
        with open(source_path, "wb") as handle:
            handle.write(b"%PDF-1.7 original")
        paragraphs = _paragraphs()
        paper = self._paper("P1", paragraphs=paragraphs)
        batch = self._batch([paper])
        with mock.patch.object(llm_client, "complete", return_value=_MODEL_OK):
            service.ensure_batch_enriched(batch)
        with open(source_path, "rb") as handle:
            self.assertEqual(handle.read(), b"%PDF-1.7 original")
        self.assertTrue(os.path.isfile(os.path.join(paper_dir, "meta.json")))

    # __TESTS_APPEND__


if __name__ == "__main__":
    unittest.main()