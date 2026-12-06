"""T153 失败矩阵与零重试：spec 5.2B.4 十二项异常、不阻断主流程、不新增错误码。"""

import hashlib
import os
import socket
import unittest
from unittest import mock

from app import card_service, qa_service, repo, translate_service
from core.translation import text as ttext
from core.translation.parse import ParseError
from infra import llm_client
from infra.errors import ERROR_CODES, AppError
from tests.translation_support import (
    BATCH_ID,
    ENGINE,
    citation_papers,
    make_batch,
    paragraph,
    seed_translation,
    translated_text,
    workspace,
    write_model,
    write_service,
)

SOURCE = "The method uses 12 layers and reports 92.5% accuracy on the benchmark dataset."


def _sha_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


class FailureCase(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        self.batch = make_batch(
            BATCH_ID,
            [
                {
                    "paper_id": "P1",
                    "title": "Paper One",
                    "paragraphs": [paragraph(SOURCE)],
                    "page_count": 1,
                }
            ],
        )
        write_service(offline=True, translation_enabled=False)

    def tearDown(self):
        self._ws.__exit__(None, None, None)

    def enable(self, offline=False):
        write_service(offline=offline, translation_enabled=True)
        if not offline:
            write_model(
                address="http://127.0.0.1:9/v1/chat/completions",
                credential="secret",
                model="default",
                last_test_ok=True,
            )

    def fill_one(self, source, reply=None, side_effect=None):
        slot = translate_service.make_slot("card", "P1", "method", source, 0, index=0)
        translate_service.plan("card", [slot], batch_id=BATCH_ID)
        items = [
            {
                "slot_id": slot["slot_id"],
                "text_hash": ttext.text_hash(source),
                "source_text": source,
            }
        ]
        with mock.patch("infra.llm_client.translate", return_value=reply, side_effect=side_effect) as patched:
            result = translate_service.fill(BATCH_ID, None, items)
        return result, patched


class TwelveFailureCasesTests(FailureCase):
    def test_case_01_model_unavailable(self):
        self.enable()
        reply = {"status": "failed", "results": {}, "error_sub": "translate_upstream"}
        result, patched = self.fill_one(SOURCE, reply=reply)
        self.assertEqual(patched.call_count, 1)
        self.assertEqual(result["results"]["card:P1:method:0"]["status"], "failed")
        self.assertEqual(
            result["results"]["card:P1:method:0"]["error_sub"], "translate_upstream"
        )
        self.assertEqual(result["untranslated"], ["card:P1:method:0"])

    def test_case_02_timeout_uses_real_socket_path_without_retry(self):
        self.enable()
        cfg = {"offline": False, "address": "http://127.0.0.1:9/v1", "model": "m"}
        payload = [{"id": 0, "text": SOURCE, "char_count": len(SOURCE), "order": 0}]
        with mock.patch.object(llm_client, "_post_json", side_effect=socket.timeout("t")) as patched:
            call = llm_client.translate(cfg, payload, "en", "zh")
        self.assertEqual(call["status"], "timeout")
        self.assertEqual(call["error_sub"], "translate_timeout")
        self.assertEqual(patched.call_count, 1)

        result, patched_fill = self.fill_one(SOURCE, reply=call)
        self.assertEqual(patched_fill.call_count, 1)
        self.assertEqual(result["results"]["card:P1:method:0"]["status"], "timeout")

    def test_case_03_unauthorized(self):
        self.enable()
        error = AppError("E_MODEL_UNAUTHORIZED", detail="401")
        with mock.patch.object(llm_client, "_post_json", side_effect=error) as patched:
            call = llm_client.translate(
                {"offline": False, "address": "http://127.0.0.1:9/v1", "model": "m"},
                [{"id": 0, "text": SOURCE, "char_count": len(SOURCE), "order": 0}],
                "en",
                "zh",
            )
        self.assertEqual(patched.call_count, 1)
        self.assertEqual(call["status"], "failed")
        self.assertEqual(call["error_sub"], "translate_unauthorized")

    def test_case_04_unparsable(self):
        self.enable()
        with mock.patch.object(llm_client, "_post_json", return_value="not json") as patched:
            call = llm_client.translate(
                {"offline": False, "address": "http://127.0.0.1:9/v1", "model": "m"},
                [{"id": 0, "text": SOURCE, "char_count": len(SOURCE), "order": 0}],
                "en",
                "zh",
            )
        self.assertEqual(patched.call_count, 1)
        self.assertEqual(call["status"], "failed")
        self.assertEqual(call["error_sub"], "translate_syntax")

    def test_case_05_lang_mismatch(self):
        self.enable()
        reply = {
            "status": "ok",
            "results": {0: "This stays in English and never becomes a Chinese translation at all."},
        }
        result, _patched = self.fill_one(SOURCE, reply=reply)
        item = result["results"]["card:P1:method:0"]
        self.assertEqual(item["status"], "failed")
        self.assertEqual(item["fail_reason"], "lang_mismatch")

    def test_case_06_numeric_mismatch(self):
        self.enable()
        reply = {"status": "ok", "results": {0: "该方法使用 13 层结构，准确率为 92.5%。"}}
        result, _patched = self.fill_one(SOURCE, reply=reply)
        item = result["results"]["card:P1:method:0"]
        self.assertEqual(item["status"], "failed")
        self.assertEqual(item["fail_reason"], "numeric_mismatch")

    def test_case_07_partial_citation_failure(self):
        self.batch = make_batch(BATCH_ID, citation_papers(paper_count=1, paragraphs_per_paper=16))
        self.enable()
        baseline = qa_service.ask(self.batch, "method")
        self.assertGreaterEqual(len(baseline["citations"]), 4)
        quotes = [item["quote"] for item in baseline["citations"]]
        seed_translation(BATCH_ID, quotes[0], status="ok")
        seed_translation(BATCH_ID, quotes[1], status="ok")
        for quote in quotes[2:4]:
            seed_translation(BATCH_ID, quote, status="failed")
        if len(quotes) > 4:
            seed_translation(BATCH_ID, quotes[4], status="timeout")

        result = qa_service.ask(self.batch, "method")
        self.assertEqual(len(result["citations"]), len(baseline["citations"]))
        self.assertEqual(
            [(item["paper_id"], item["page"], item["para"]) for item in result["citations"]],
            [(item["paper_id"], item["page"], item["para"]) for item in baseline["citations"]],
        )
        statuses = [item["translation_status"] for item in result["citations"]]
        self.assertEqual(statuses[:2], ["ok", "ok"])
        self.assertEqual(statuses[2:4], ["failed", "failed"])
        self.assertNotIn("", statuses)
        self.assertNotIn(None, statuses)
        self.assertEqual(result["translation_summary"]["failed"], 4)
        self.assertEqual(result["translation_summary"]["timeout"], 2)

    def test_case_08_offline_switched_during_use(self):
        self.enable(offline=False)
        slot = translate_service.make_slot("card", "P1", "method", SOURCE, 0, index=0)
        translate_service.plan("card", [slot], batch_id=BATCH_ID)
        write_service(offline=True, translation_enabled=True)
        items = [
            {
                "slot_id": slot["slot_id"],
                "text_hash": ttext.text_hash(SOURCE),
                "source_text": SOURCE,
            }
        ]
        with mock.patch("infra.llm_client.translate") as patched:
            with self.assertRaises(AppError) as ctx:
                translate_service.fill(BATCH_ID, None, items)
        self.assertEqual(ctx.exception.code, "E_OFFLINE_BLOCKED")
        self.assertEqual(ctx.exception.detail["sub"], "translate_offline")
        self.assertEqual(patched.call_count, 0)

        write_service(offline=True, translation_enabled=False)
        with self.assertRaises(AppError) as disabled:
            translate_service.fill(BATCH_ID, None, items)
        self.assertEqual(disabled.exception.detail["sub"], "translation_disabled")

    def test_case_09_quota_exhausted(self):
        self.enable()
        sources = [
            "Quota source {num} keeps 12 layers and 92.5% accuracy on the dataset. ".format(num=index)
            * 8
            for index in range(14)
        ]
        slots = [
            translate_service.make_slot("card", "P1", "method", source, index, index=index)
            for index, source in enumerate(sources)
        ]
        translate_service.plan("card", slots, batch_id=BATCH_ID)
        items = [
            {
                "slot_id": slot["slot_id"],
                "text_hash": ttext.text_hash(slot["source_text"]),
                "source_text": slot["source_text"],
            }
            for slot in slots
        ]
        calls = []

        def fake(cfg, payload, src_lang, dst_lang):
            calls.append(payload)
            return {
                "status": "ok",
                "results": {item["id"]: translated_text(item["text"], 40) for item in payload},
            }

        with mock.patch("infra.llm_client.translate", side_effect=fake):
            result = translate_service.fill(BATCH_ID, None, items)
        self.assertLessEqual(result["budget"]["used_calls"], 3)
        self.assertLessEqual(result["budget"]["used_chars"], 9000)
        hits = {
            item.get("quota_hit")
            for item in result["results"].values()
            if item["status"] == "quota_exceeded"
        }
        self.assertTrue(hits)
        self.assertTrue(hits <= {"task_calls", "task_chars", "item", "citation", "answer", "card", "table"})
        self.assertIn("task_calls", hits)
        self.assertNotIn("", result["untranslated"])

    def test_case_10_chinese_text_not_triggered(self):
        self.enable()
        slot = translate_service.make_slot(
            "card", "P1", "method", "该方法在数据集上取得了稳定的准确率并给出结论。", 0, index=0
        )
        planned = translate_service.plan("card", [slot], batch_id=BATCH_ID)
        self.assertEqual(planned["hits"]["card:P1:method:0"]["status"], "skipped")
        self.assertEqual(planned["summary"]["skipped"], 1)
        items = [
            {
                "slot_id": slot["slot_id"],
                "text_hash": ttext.text_hash(slot["source_text"]),
                "source_text": slot["source_text"],
            }
        ]
        with mock.patch("infra.llm_client.translate") as patched:
            result = translate_service.fill(BATCH_ID, None, items)
        self.assertEqual(patched.call_count, 0)
        self.assertEqual(result["results"]["card:P1:method:0"]["status"], "skipped")

    def test_case_11_corrupt_cache_recovers(self):
        self.enable()
        value = seed_translation(BATCH_ID, SOURCE)
        bucket = ttext.bucket_of(value)
        target = repo.translation_shard_path(BATCH_ID, bucket)
        with open(target, "w", encoding="utf-8") as handle:
            handle.write("{broken")
        slot = translate_service.make_slot("card", "P1", "method", SOURCE, 0, index=0)
        planned = translate_service.plan("card", [slot], batch_id=BATCH_ID)
        self.assertEqual(planned["hits"]["card:P1:method:0"]["status"], "pending")

        items = [
            {
                "slot_id": slot["slot_id"],
                "text_hash": ttext.text_hash(SOURCE),
                "source_text": SOURCE,
            }
        ]
        reply = {"status": "ok", "results": {0: translated_text(SOURCE, 40)}}
        with mock.patch("infra.llm_client.translate", return_value=reply) as patched:
            result = translate_service.fill(BATCH_ID, None, items)
        self.assertEqual(patched.call_count, 1)
        self.assertEqual(result["results"]["card:P1:method:0"]["status"], "ok")
        shard = repo.load_translation_shard(BATCH_ID, bucket)
        self.assertIn(value, shard["entries"])

    def test_case_12_disabled_with_history(self):
        self.enable()
        card = card_service.generate_card(self.batch, "P1")
        item_texts = [
            item["text"] for section in card["sections"] for item in section["items"]
        ]
        for text in item_texts:
            seed_translation(BATCH_ID, text)
        card = card_service.generate_card(self.batch, "P1", force_regenerate=True)
        self.assertTrue(any(item.get("translation") for section in card["sections"] for item in section["items"]))

        shard_files = []
        for root, _dirs, files in os.walk(os.path.join(repo.paths.translations_dir(BATCH_ID))):
            shard_files.extend(os.path.join(root, name) for name in files if name.endswith(".json"))
        before = {path: _sha_file(path) for path in shard_files}

        write_service(offline=True, translation_enabled=False)
        stripped = card_service.get_card(BATCH_ID, "P1")
        for section in stripped["sections"]:
            for item in section["items"]:
                self.assertNotIn("translation", item)
        self.assertNotIn("translation_summary", stripped)
        after = {path: _sha_file(path) for path in shard_files}
        self.assertEqual(before, after)


class RetryAndRecordTests(FailureCase):
    def test_zero_retry_per_segment(self):
        self.enable()
        sources = [
            ("Segment source {num} reports 12 layers and 92.5% accuracy. ".format(num=index) * 10)
            for index in range(6)
        ]
        slots = [
            translate_service.make_slot("card", "P1", "method", source, index, index=index)
            for index, source in enumerate(sources)
        ]
        translate_service.plan("card", slots, batch_id=BATCH_ID)
        items = [
            {
                "slot_id": slot["slot_id"],
                "text_hash": ttext.text_hash(slot["source_text"]),
                "source_text": slot["source_text"],
            }
            for slot in slots
        ]
        timeout = {"status": "timeout", "results": {}, "error_sub": "translate_timeout"}
        with mock.patch("infra.llm_client.translate", return_value=timeout) as patched:
            result = translate_service.fill(BATCH_ID, None, items)
        self.assertEqual(patched.call_count, 2)
        self.assertEqual(result["budget"]["used_calls"], 2)
        self.assertTrue(all(item["status"] == "timeout" for item in result["results"].values()))

    def test_error_codes_unchanged(self):
        self.assertEqual(len(ERROR_CODES), 35)  # Two explicit reading errors; no translation-specific codes added.
        self.assertEqual([code for code in ERROR_CODES if "TRANSLAT" in code], [])

    def test_records_contain_no_paper_body(self):
        self.enable()
        result, _patched = self.fill_one(
            SOURCE, reply={"status": "ok", "results": {0: translated_text(SOURCE, 40)}}
        )
        self.assertEqual(result["results"]["card:P1:method:0"]["status"], "ok")
        records = repo.read_records(BATCH_ID, "translation")
        self.assertTrue(records)
        for record in records:
            self.assertNotIn("text", record)
            self.assertNotIn("source_text", record)
            self.assertEqual(record["lang_pair"], "en->zh")

    def test_parse_error_type_is_stdlib_value_error(self):
        self.assertTrue(issubclass(ParseError, ValueError))


if __name__ == "__main__":
    unittest.main()
