"""T160 双语输出契约：接口 39/40/41 与既有接口可选增量。"""

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from app import card_service, compare_service, repo, translate_service
from core.translation import LIMITS
from core.translation import text as ttext
from infra.store import init_workspace, paths
from tests.translation_support import (
    citation_papers,
    make_batch,
    translated_text,
)
from web import handler
from web.server import AppServer, shutdown_gracefully

BATCH_ID = "b_20261119130000_cnt1"
STATE = {}


def base_url():
    return "http://127.0.0.1:{}".format(STATE["port"])


def call(method, path, body=None, timeout=20):
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(base_url() + path, data=data, method=method)
    request.add_header("Origin", base_url())
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def write_service(offline=False, enabled=True):
    repo.write_json_abs(
        os.path.join(paths.data_dir(), "config", "service.json"),
        {
            "format_version": 1,
            "offline": offline,
            "mode": "retrieval",
            "log_level": "INFO",
            "translation_enabled": enabled,
        },
    )


def write_model():
    repo.write_json_abs(
        os.path.join(paths.data_dir(), "config", "model.json"),
        {
            "format_version": 1,
            "address": "http://127.0.0.1:9/v1/chat/completions",
            "credential": "secret",
            "model": "default",
            "last_test": {"ok": True, "at": "2026-11-19T12:00:00", "message": "stub"},
        },
    )


def fake_translate(cfg, payload, src_lang, dst_lang):
    return {
        "status": "ok",
        "results": {
            index: translated_text(item["text"], 120)
            for index, item in enumerate(payload)
        },
    }


def setUpModule():
    STATE["tmp"] = tempfile.mkdtemp(prefix="pr_contract_data_")
    STATE["old_dir"] = paths._DATA_DIR
    init_workspace(STATE["tmp"])
    make_batch(BATCH_ID, citation_papers(paper_count=2, paragraphs_per_paper=12))
    write_service()
    write_model()
    STATE["server"] = AppServer(
        ("127.0.0.1", 0), handler.ApiHandler, static_version="contract"
    )
    STATE["port"] = STATE["server"].server_address[1]
    STATE["thread"] = threading.Thread(
        target=STATE["server"].serve_forever, name="test-translation-contract", daemon=True
    )
    STATE["thread"].start()


def tearDownModule():
    server = STATE.get("server")
    if server is not None:
        shutdown_gracefully(server, timeout=3.0)
    thread = STATE.get("thread")
    if thread is not None:
        thread.join(5.0)
    paths._DATA_DIR = STATE.get("old_dir")
    shutil.rmtree(STATE.get("tmp", ""), ignore_errors=True)


class TranslationContractTests(unittest.TestCase):
    def setUp(self):
        write_service()
        write_model()

    def assert_ok(self, payload):
        self.assertIs(payload.get("ok"), True)
        self.assertIsInstance((payload.get("meta") or {}).get("request_id"), str)

    def assert_error(self, payload, code):
        self.assertIs(payload.get("ok"), False)
        error = payload.get("error") or {}
        self.assertEqual(error.get("code"), code)
        self.assertIsInstance(error.get("message"), str)

    def qa_points(self):
        status, payload = call(
            "POST",
            "/api/v1/batches/{}/qa".format(BATCH_ID),
            {"question": "method", "mode": "retrieval"},
        )
        self.assertEqual(status, 200)
        self.assert_ok(payload)
        return payload["data"]

    def fill_once(self, slot_id, source, text_hash=None):
        return call(
            "POST",
            "/api/v1/translation/fill",
            {
                "batch_id": BATCH_ID,
                "items": [
                    {
                        "slot_id": slot_id,
                        "source_text": source,
                        "text_hash": text_hash or ttext.text_hash(source),
                    }
                ],
            },
        )

    def test_translation_settings_contract(self):
        status, payload = call("GET", "/api/v1/settings/translation")
        self.assertEqual(status, 200)
        self.assert_ok(payload)
        data = payload["data"]
        for key in ("enabled", "available", "degraded_reason", "target_lang", "limits"):
            self.assertIn(key, data)
        self.assertIs(data["enabled"], True)
        self.assertIs(data["available"], True)
        self.assertIsNone(data["degraded_reason"])
        self.assertEqual(data["target_lang"], "zh")
        self.assertEqual(set(data["limits"]), set(LIMITS))
        self.assertEqual(data["limits"], dict(LIMITS))

        status, payload = call(
            "PATCH", "/api/v1/settings/translation", {"enabled": True}
        )
        self.assertEqual(status, 200)
        self.assert_ok(payload)
        self.assertIs(payload["data"]["enabled"], True)
        self.assertIs(payload["data"]["changed"], False)

        status, payload = call(
            "PATCH", "/api/v1/settings/translation", {"enabled": "yes"}
        )
        self.assertEqual(status, 400)
        self.assert_error(payload, "E_FIELD_INVALID")
        self.assertEqual(payload["error"]["detail"], {"sub": "enabled_not_bool"})

        status, payload = call(
            "PATCH", "/api/v1/settings/translation", {"enabled": False}
        )
        self.assertIs(payload["data"]["changed"], True)
        status, payload = call("GET", "/api/v1/settings/translation")
        self.assertIs(payload["data"]["available"], False)
        self.assertEqual(payload["data"]["degraded_reason"], "disabled_by_user")
        call("PATCH", "/api/v1/settings/translation", {"enabled": True})

    def test_fill_contract_and_idempotency(self):
        data = self.qa_points()
        source = data["points"][0]["text"]
        with mock.patch("infra.llm_client.translate", side_effect=fake_translate) as patched:
            status, payload = self.fill_once("qa:0:0", source)
            self.assertEqual(status, 200)
            self.assert_ok(payload)
            result = payload["data"]
            self.assertEqual(set(result), {"results", "budget", "untranslated"})
            self.assertEqual(result["results"]["qa:0:0"]["status"], "ok")
            self.assertTrue(result["results"]["qa:0:0"]["text"])
            self.assertEqual(
                result["budget"]["used_calls"], 1
            )
            self.assertEqual(result["budget"]["used_chars"], len(source))
            self.assertLessEqual(result["budget"]["max_calls"], LIMITS["task_calls"])
            self.assertLessEqual(result["budget"]["max_chars"], LIMITS["task_chars"])
            self.assertEqual(result["untranslated"], [])

            status, again = self.fill_once("qa:0:0", source)
            self.assertEqual(again["data"]["results"]["qa:0:0"]["status"], "ok")
            self.assertEqual(again["data"]["budget"]["used_calls"], 0)
            self.assertEqual(patched.call_count, 1)

    def test_fill_error_subcodes(self):
        data = self.qa_points()
        source = data["points"][0]["text"]

        status, payload = self.fill_once("qa:0:0", source, text_hash="sha256:" + "0" * 64)
        self.assertEqual(status, 400)
        self.assert_error(payload, "E_FIELD_INVALID")
        self.assertEqual(payload["error"]["detail"], {"sub": "hash_mismatch"})

        status, payload = self.fill_once("card:P1:method:7", source)
        self.assertEqual(status, 400)
        self.assert_error(payload, "E_FIELD_INVALID")
        self.assertEqual(payload["error"]["detail"], {"sub": "unknown_slot"})

        status, payload = call(
            "POST",
            "/api/v1/translation/fill",
            {"items": [{"slot_id": "qa:0:0", "source_text": source}]},
        )
        self.assertEqual(status, 400)
        self.assert_error(payload, "E_FIELD_INVALID")

        call("PATCH", "/api/v1/settings/translation", {"enabled": False})
        status, payload = self.fill_once("qa:0:0", source)
        self.assertEqual(status, 409)
        self.assert_error(payload, "E_OFFLINE_BLOCKED")
        self.assertEqual(payload["error"]["detail"], {"sub": "translation_disabled"})
        call("PATCH", "/api/v1/settings/translation", {"enabled": True})

        write_service(offline=True, enabled=True)
        status, payload = self.fill_once("qa:0:0", source)
        self.assertEqual(status, 409)
        self.assert_error(payload, "E_OFFLINE_BLOCKED")
        self.assertEqual(payload["error"]["detail"], {"sub": "translate_offline"})
        write_service(offline=False, enabled=True)

        oversized = ("Method note " + source * 80)[:LIMITS["task_chars"] + 1]
        slot = translate_service.make_slot("card", "P1", "method", oversized, 0, index=0)
        translate_service.plan("card", [slot], batch_id=BATCH_ID)
        status, payload = self.fill_once("card:P1:method:0", oversized)
        self.assertEqual(status, 400)
        self.assert_error(payload, "E_FIELD_INVALID")
        self.assertEqual(payload["error"]["detail"], {"sub": "too_large"})

    def test_purge_contract(self):
        source = self.qa_points()["points"][1]["text"]
        with mock.patch("infra.llm_client.translate", side_effect=fake_translate):
            status, payload = self.fill_once("qa:0:1", source)
        self.assertEqual(status, 200)
        self.assert_ok(payload)

        status, payload = call(
            "DELETE", "/api/v1/batches/{}/translations".format(BATCH_ID), {}
        )
        self.assertEqual(status, 428)
        self.assert_error(payload, "E_CONFIRM_REQUIRED")

        status, payload = call(
            "DELETE", "/api/v1/batches/{}/translations".format(BATCH_ID), {"confirm": True}
        )
        self.assertEqual(status, 200)
        self.assert_ok(payload)
        data = payload["data"]
        self.assertEqual(data["batch_id"], BATCH_ID)
        self.assertGreaterEqual(data["purged_entries"], 1)
        self.assertGreater(data["freed_bytes"], 0)

        status, payload = call(
            "DELETE",
            "/api/v1/batches/{}/translations?confirm=true".format(BATCH_ID),
            {},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["purged_entries"], 0)
        self.assertEqual(payload["data"]["freed_bytes"], 0)

    def test_existing_endpoints_optional_fields(self):
        data = self.qa_points()
        for key in (
            "quote_translation",
            "translation_status",
            "translation_lang",
            "translation_meta",
        ):
            self.assertIn(key, data["citations"][0])
        self.assertIn("translation", data["points"][0])
        self.assertIn("translation_summary", data)
        self.assertEqual(
            set(data["translation_summary"]),
            {
                "total",
                "ok",
                "pending",
                "quota_exceeded",
                "failed",
                "timeout",
                "skipped",
                "absent",
                "chars",
                "enabled",
                "degraded_reason",
            },
        )

        batch = repo.load_batch(BATCH_ID)
        card_service.generate_card(batch, "P1")
        status, payload = call(
            "GET", "/api/v1/batches/{}/papers/P1/card".format(BATCH_ID)
        )
        self.assertEqual(status, 200)
        card = payload["data"]

        self.assertIn("translation_summary", card)
        self.assertIn("translation_enabled_at_gen", card)
        self.assertTrue(
            any("translation" in item for section in card["sections"] for item in section["items"])
        )

        table = compare_service.generate_table(batch, ["P1", "P2"])
        status, payload = call(
            "GET",
            "/api/v1/batches/{}/comparisons/{}".format(BATCH_ID, table["table_id"]),
        )
        self.assertEqual(status, 200)
        table_data = payload["data"]
        self.assertIn("translation_summary", table_data)
        present = [
            table_data["cells"][dimension][paper_id]
            for dimension in table_data["dimensions"]
            for paper_id in ("P1", "P2")
            if table_data["cells"][dimension][paper_id]["state"] == "present"
        ]
        self.assertTrue(present)
        self.assertTrue(all("translation" in cell for cell in present))

        status, payload = call("GET", "/api/v1/storage")
        self.assertEqual(status, 200)
        self.assertIn("translation_cache", payload["data"])
        self.assertIn("quota", payload["data"]["translation_cache"])

        status, payload = call("GET", "/api/v1/capabilities")
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["translation"]["limits"], dict(LIMITS))

        status, payload = call("GET", "/api/v1/settings")
        self.assertIs(payload["data"]["translation_enabled"], True)

    def test_internal_route_is_hidden_by_default(self):
        public = {(item["method"], item["path"]) for item in handler.route_table()}
        self.assertNotIn(
            ("DELETE", "/api/v1/batches/{bid}/translations"), public
        )
        hidden = {
            (item["method"], item["path"]): item
            for item in handler.route_table(include_internal=True)
            if item.get("internal")
        }
        self.assertIn(("DELETE", "/api/v1/batches/{bid}/translations"), hidden)
        self.assertEqual(
            handler.ROUTER.count(include_internal=True) - handler.ROUTER.count(), 2
        )


if __name__ == "__main__":
    unittest.main()