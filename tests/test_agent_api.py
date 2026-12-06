"""Agent HTTP 路由契约测试（r9 组⑦·7.5）：独立服务器，4 条新路由矩阵。"""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

from http.server import ThreadingHTTPServer

from web import handler
from web.server import AppServer, shutdown_gracefully

import tests.translation_support as support
from tests.reading_support import with_reading_model
from app import batch_service, ingest_service, tasks
from infra.store import init_workspace, paths
from infra.errors import AppError
from tests.fixtures import make_fixtures

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STATE = {}


def base_url():
    return "http://127.0.0.1:{}".format(STATE["port"])


def call(method, path, body=None, headers=None):
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(base_url() + path, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    request.add_header("Origin", base_url())
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except ValueError:
            payload = {}
        return exc.code, payload


def setUpModule():
    make_fixtures.ensure()
    STATE["tmp"] = tempfile.mkdtemp(prefix="agent_api_ut_")
    STATE["old_dir"] = paths._DATA_DIR
    STATE["old_traces"] = paths._TRACES_DIR
    tasks.TASKS._tasks.clear()
    tasks.IDEMPOTENCY._data.clear()
    support.reset_runtime()
    init_workspace(STATE["tmp"])
    support.write_service(offline=True)
    paths.set_traces_dir(os.path.join(STATE["tmp"], "traces"))
    STATE["server"] = AppServer(
        ("127.0.0.1", 0), handler.ApiHandler, static_version="test0001"
    )
    STATE["port"] = STATE["server"].server_address[1]
    STATE["thread"] = threading.Thread(
        target=STATE["server"].serve_forever, name="test-agent-api", daemon=True
    )
    STATE["thread"].start()
    batch = batch_service.create_batch("Agent API 契约批次")
    STATE["bid"] = batch["batch_id"]
    with open(
        os.path.join(PROJECT_ROOT, "tests", "fixtures", "simple_en.pdf"), "rb"
    ) as handle:
        data = handle.read()
    resp = ingest_service.ingest_async(STATE["bid"], data, "simple_en.pdf")
    task_id = resp["task_id"]
    for _ in range(150):
        record = tasks.get_task(task_id)
        if record and record["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)
    assert record["status"] == "completed", record


def tearDownModule():
    server = STATE.get("server")
    if server is not None:
        shutdown_gracefully(server, timeout=3.0)
    thread = STATE.get("thread")
    if thread is not None:
        thread.join(5.0)
    support.reset_runtime()
    paths._DATA_DIR = STATE.get("old_dir")
    paths._TRACES_DIR = STATE.get("old_traces")
    shutil.rmtree(STATE.get("tmp", ""), ignore_errors=True)


class AgentApiContractTests(unittest.TestCase):
    def test_model_reading_without_configuration_does_not_claim_success(self):
        from unittest.mock import patch
        with patch("app.model_reading.configuration", side_effect=AppError("E_READING_CONFIG")):
            status, payload = call("POST", "/api/v1/agent", {"batch_id": STATE["bid"], "text": "P1 用了什么数据"})
        data = payload.get("data", payload)
        self.assertEqual(data["status"], "failed")
        self.assertIsNone(data.get("result"))

    @with_reading_model
    def test_agent_post_rag_routes(self):
        status, payload = call(
            "POST",
            "/api/v1/agent",
            {"batch_id": STATE["bid"], "text": "P1 用了什么数据"},
        )
        self.assertEqual(status, 200)
        data = payload.get("data", payload)
        self.assertEqual(data["route"], "rag_qa")
        self.assertIn(data["status"], ("success", "degraded"))

    @with_reading_model
    def test_agent_post_skill_returns_200_with_result(self):
        status, payload = call(
            "POST",
            "/api/v1/agent",
            {"batch_id": STATE["bid"], "text": "帮我速读 P1"},
        )
        self.assertIn(status, (200, 202))
        data = payload.get("data", payload)
        self.assertEqual(data["route"], "speed_read")
        self.assertEqual(data["skill"]["name"], "paper-reading")
        if status == 202:
            self.assertTrue(data["task_id"])

    def test_agent_post_rejection_200_business_state(self):
        status, payload = call(
            "POST",
            "/api/v1/agent",
            {"batch_id": STATE["bid"], "text": "请生成一篇论文正文"},
        )
        self.assertEqual(status, 200)
        data = payload.get("data", payload)
        self.assertEqual(data["status"], "rejected")

    def test_agent_post_batch_not_found_404(self):
        status, payload = call(
            "POST",
            "/api/v1/agent",
            {"batch_id": "b_20260101000000_abcd", "text": "P1 是什么"},
        )
        self.assertEqual(status, 404)

    def test_agent_post_invalid_action_400(self):
        status, payload = call(
            "POST",
            "/api/v1/agent",
            {"batch_id": STATE["bid"], "text": "x", "action": "bad_action"},
        )
        self.assertEqual(status, 400)

    def test_agent_post_text_over_limit_400(self):
        status, payload = call(
            "POST",
            "/api/v1/agent",
            {"batch_id": STATE["bid"], "text": "x" * 501},
        )
        self.assertEqual(status, 400)

    def test_agent_post_missing_batch_400(self):
        status, payload = call("POST", "/api/v1/agent", {"text": "P1"})
        self.assertEqual(status, 400)

    @with_reading_model
    def test_agent_post_task_detail_polling(self):
        status, payload = call(
            "POST",
            "/api/v1/agent",
            {"batch_id": STATE["bid"], "text": "帮我速读 P1", "force_regenerate": True},
        )
        data = payload.get("data", payload)
        task_id = data.get("task_id")
        if task_id:
            for _ in range(150):
                poll_status, poll_payload = call(
                    "GET", "/api/v1/tasks/{}".format(task_id)
                )
                task = poll_payload.get("data", poll_payload)
                if task.get("status") in ("completed", "failed"):
                    break
                time.sleep(0.1)
            self.assertEqual(task["status"], "completed")

    def test_idempotency_replay(self):
        headers = {"Idempotency-Key": "agent-test-key-001"}
        body = {
            "batch_id": STATE["bid"],
            "text": "请生成一篇论文正文",
            "trigger_source": "test_script",
            "environment": "test",
        }
        status1, payload1 = call("POST", "/api/v1/agent", body, headers)
        status2, payload2 = call("POST", "/api/v1/agent", body, headers)
        self.assertEqual(status1, status2)
        data2 = payload2.get("data", payload2)
        self.assertTrue(data2.get("replayed"))

    def test_agent_info_meta(self):
        status, payload = call("GET", "/api/v1/agent")
        self.assertEqual(status, 200)
        data = payload.get("data", payload)
        self.assertTrue(data["enabled"])
        self.assertEqual(data["intent_judge"]["method"], "rule")
        self.assertIn("limitations", data["intent_judge"])
        skill_names = {item["name"] for item in data["skills"]}
        self.assertEqual(skill_names, {"paper-reading", "paper-comparison"})
        self.assertEqual(data["tools"][0]["name"], "metadata_query")
        self.assertEqual(data["limits"]["max_steps"], 50)

    def test_traces_list_and_filter(self):
        call(
            "POST",
            "/api/v1/agent",
            {
                "batch_id": STATE["bid"],
                "text": "请生成一篇论文正文",
                "environment": "test",
            },
        )
        status, payload = call(
            "GET", "/api/v1/traces?environment=test&status=rejected"
        )
        self.assertEqual(status, 200)
        data = payload.get("data", payload)
        self.assertGreaterEqual(data["total"], 1)
        self.assertTrue(all(i["status"] == "rejected" for i in data["items"]))

    def test_traces_pagination(self):
        status, payload = call("GET", "/api/v1/traces?limit=1&offset=0")
        self.assertEqual(status, 200)
        data = payload.get("data", payload)
        self.assertLessEqual(len(data["items"]), 1)

    def test_trace_detail_roundtrip(self):
        _, payload = call(
            "POST",
            "/api/v1/agent",
            {
                "batch_id": STATE["bid"],
                "text": "帮我看看这几篇",
                "environment": "test",
            },
        )
        data = payload.get("data", payload)
        status, detail = call("GET", "/api/v1/traces/{}".format(data["trace_id"]))
        self.assertEqual(status, 200)
        detail_data = detail.get("data", detail)
        self.assertEqual(detail_data["trace_id"], data["trace_id"])

    def test_trace_detail_not_found_404(self):
        status, payload = call("GET", "/api/v1/traces/tr_000000000000")
        self.assertEqual(status, 404)

    def test_trace_detail_invalid_id_403_or_404(self):
        status, payload = call("GET", "/api/v1/traces/../../etc")
        self.assertIn(status, (403, 404, 400))

    @with_reading_model
    def test_r15_sync_result_ref_matches_trace(self):
        status, payload = call(
            "POST",
            "/api/v1/agent",
            {
                "batch_id": STATE["bid"],
                "text": "帮我速读 P1",
                "force_regenerate": True,
            },
        )
        self.assertIn(status, (200, 202))
        data = payload.get("data", payload)
        trace_id = data["trace_id"]
        _, detail = call("GET", "/api/v1/traces/{}".format(trace_id))
        detail_data = detail.get("data", detail)
        if status == 200:
            self.assertEqual(data["route"], "speed_read")
            self.assertTrue(data.get("result_id"))
            ref = detail_data.get("result_ref") or {}
            self.assertEqual(ref.get("type"), "card")
            self.assertEqual(ref.get("card_id"), data["result_id"])
        else:
            ref = None
            for _ in range(150):
                _, polled = call("GET", "/api/v1/traces/{}".format(trace_id))
                ref = (polled.get("data", polled) or {}).get("result_ref")
                if ref:
                    break
                time.sleep(0.1)
            self.assertIsNotNone(ref)
            self.assertEqual(ref.get("type"), "card")

    def test_r15_rejected_trace_has_no_result_ref(self):
        status, payload = call(
            "POST",
            "/api/v1/agent",
            {
                "batch_id": STATE["bid"],
                "text": "请生成一篇论文正文",
                "environment": "test",
            },
        )
        self.assertEqual(status, 200)
        data = payload.get("data", payload)
        self.assertEqual(data["status"], "rejected")
        self.assertIsNone(data.get("result_id"))
        _, detail = call("GET", "/api/v1/traces/{}".format(data["trace_id"]))
        detail_data = detail.get("data", detail)
        self.assertTrue(detail_data.get("termination_reason"))
        self.assertIsNone(detail_data.get("result_ref"))

    def test_cross_origin_rejected(self):
        # Origin 校验仅对写方法（POST）生效，与既有契约一致
        request = urllib.request.Request(
            base_url() + "/api/v1/agent",
            data=json.dumps({"batch_id": STATE["bid"], "text": "P1"}).encode("utf-8"),
            method="POST",
        )
        request.add_header("Content-Type", "application/json")
        request.add_header("Origin", "http://evil.example.com")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                status = response.status
        except urllib.error.HTTPError as exc:
            status = exc.code
        self.assertEqual(status, 403)


if __name__ == "__main__":
    unittest.main()
