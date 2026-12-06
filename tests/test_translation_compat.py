"""T159 老数据兼容专项：无译文四字段的历史结果可读且零写入。"""

import hashlib
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import repo
from infra.store import init_workspace, paths
from tests.translation_support import make_batch, english_paragraphs
from web import handler
from web.server import AppServer, shutdown_gracefully

BATCH_ID = "b_20261119000000_leg1"
LEGACY_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "legacy")
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = {}


def base_url():
    return "http://127.0.0.1:{}".format(STATE["port"])


def call(method, path, body=None, timeout=15):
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


def _sha_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _samples():
    base = paths.batch_dir(BATCH_ID)
    return {
        "card": os.path.join(base, "cards", "card_legacy0001.json"),
        "table": os.path.join(base, "tables", "table_legacy0001.json"),
        "records": os.path.join(base, "records", "202611.jsonl"),
        "service": os.path.join(paths.data_dir(), "config", "service.json"),
    }


def _prepare():
    make_batch(
        BATCH_ID,
        [
            {
                "paper_id": "P1",
                "title": "Legacy Paper",
                "paragraphs": english_paragraphs(6),
                "page_count": 1,
            },
            {
                "paper_id": "P2",
                "title": "Legacy Two",
                "paragraphs": english_paragraphs(6),
                "page_count": 1,
            },
        ],
    )
    base = paths.batch_dir(BATCH_ID)
    shutil.copy2(
        os.path.join(LEGACY_DIR, "card.json"),
        os.path.join(base, "cards", "card_legacy0001.json"),
    )
    shutil.copy2(
        os.path.join(LEGACY_DIR, "table.json"),
        os.path.join(base, "tables", "table_legacy0001.json"),
    )
    os.makedirs(os.path.join(base, "records"), exist_ok=True)
    shutil.copy2(
        os.path.join(LEGACY_DIR, "records.jsonl"),
        os.path.join(base, "records", "202611.jsonl"),
    )
    repo.write_json_abs(
        os.path.join(paths.data_dir(), "config", "service.json"),
        {"format_version": 1, "offline": True, "mode": "retrieval", "log_level": "INFO"},
    )


def setUpModule():
    STATE["tmp"] = tempfile.mkdtemp(prefix="pr_legacy_data_")
    STATE["old_dir"] = paths._DATA_DIR
    init_workspace(STATE["tmp"])
    _prepare()
    STATE["server"] = AppServer(
        ("127.0.0.1", 0), handler.ApiHandler, static_version="legacy01"
    )
    STATE["port"] = STATE["server"].server_address[1]
    STATE["thread"] = threading.Thread(
        target=STATE["server"].serve_forever, name="test-translation-compat", daemon=True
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


class LegacyCompatTests(unittest.TestCase):
    def snapshot(self):
        return {
            name: (_sha_file(path), os.stat(path).st_mtime_ns)
            for name, path in _samples().items()
        }

    def assert_ok(self, payload):
        self.assertIs(payload.get("ok"), True)
        self.assertIn("data", payload)
        self.assertIsInstance((payload.get("meta") or {}).get("request_id"), str)

    def test_qa_records_read_without_translation_fields(self):
        before = self.snapshot()
        status, payload = call(
            "GET", "/api/v1/batches/{}/qa/records".format(BATCH_ID)
        )
        self.assertEqual(status, 200)
        self.assert_ok(payload)
        items = payload["data"]["items"]
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["record_id"], "rec_legacy0001")
        self.assertIsNone(item["translation_stats"])
        self.assertNotIn("translation_summary", item)
        self.assertEqual(item["determination"], "hit")
        self.assertEqual(self.snapshot(), before)

    def test_card_read_without_translation_block(self):
        before = self.snapshot()
        status, payload = call(
            "GET", "/api/v1/batches/{}/papers/P1/card".format(BATCH_ID)
        )
        self.assertEqual(status, 200)
        self.assert_ok(payload)
        card = payload["data"]
        self.assertEqual(card["format_version"], 1)
        self.assertEqual(card["card_id"], "card_legacy0001")
        self.assertNotIn("translation_summary", card)
        self.assertNotIn("translation_enabled_at_gen", card)
        items = [item for section in card["sections"] for item in section["items"]]
        self.assertTrue(items)
        for item in items:
            self.assertNotIn("translation", item)
            self.assertEqual(item["kind"], "quote")
            self.assertTrue(item["citations"])
        self.assertEqual(self.snapshot(), before)

    def test_table_read_without_translation_block(self):
        before = self.snapshot()
        status, payload = call(
            "GET",
            "/api/v1/batches/{}/comparisons/table_legacy0001".format(BATCH_ID),
        )
        self.assertEqual(status, 200)
        self.assert_ok(payload)
        table = payload["data"]
        self.assertEqual(table["format_version"], 1)
        self.assertNotIn("translation_summary", table)
        self.assertEqual(len(table["dimensions"]), 4)
        for dimension, columns in table["cells"].items():
            self.assertEqual(len(columns), 2)
            for cell in columns.values():
                self.assertNotIn("translation", cell)
                self.assertTrue(cell["text"])
        for caveat in table["caveats"]:
            self.assertNotIn("translation", caveat)
        self.assertEqual(self.snapshot(), before)

    def test_legacy_service_config_defaults_to_enabled(self):
        before = self.snapshot()
        status, payload = call("GET", "/api/v1/settings")
        self.assertEqual(status, 200)
        self.assert_ok(payload)
        self.assertIs(payload["data"]["translation_enabled"], True)
        self.assertIs(payload["data"]["offline"], True)
        self.assertEqual(self.snapshot(), before)

        with open(_samples()["service"], "r", encoding="utf-8") as handle:
            service = json.load(handle)
        self.assertNotIn("translation_enabled", service)

    def test_frontend_treats_missing_status_as_absent(self):
        with open(
            os.path.join(PROJECT_ROOT, "static", "js", "components", "bilingual.js"),
            "r",
            encoding="utf-8",
        ) as handle:
            bilingual = handle.read()
        self.assertIn('return { status: "absent" };', bilingual)
        self.assertIn("const INLINE_STATUSES = [\"absent\", \"skipped\"]", bilingual)

        with open(
            os.path.join(PROJECT_ROOT, "static", "js", "components", "citation.js"),
            "r",
            encoding="utf-8",
        ) as handle:
            citation = handle.read()
        self.assertIn('citation.translation_status || "absent"', citation)


if __name__ == "__main__":
    unittest.main()