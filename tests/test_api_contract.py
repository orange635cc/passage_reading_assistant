"""T82 接口契约验收：路由表、响应包、错误码、幂等与异步轮询。"""

import json
import os
import shutil
import socket
import tempfile
import threading
import time
import unittest
from tests.reading_support import with_reading_model
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app import tasks
from core.retrieval import thresholds
from infra.errors import ERROR_CODES
from infra.store import init_workspace, paths
from tests.fixtures import make_fixtures
from web import handler
from web.server import AppServer, shutdown_gracefully

EXPECTED_ROUTES = {
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/batches"),
    ("POST", "/api/v1/batches"),
    ("GET", "/api/v1/batches/{bid}"),
    ("DELETE", "/api/v1/batches/{bid}"),
    ("POST", "/api/v1/batches/{bid}/papers"),
    ("GET", "/api/v1/batches/{bid}/papers/{pid}"),
    ("GET", "/api/v1/batches/{bid}/papers/{pid}/source"),
    ("DELETE", "/api/v1/batches/{bid}/papers/{pid}"),
    ("POST", "/api/v1/batches/{bid}/papers/{pid}/reparse"),
    ("GET", "/api/v1/tasks/{tid}"),
    ("GET", "/api/v1/tasks"),
    ("POST", "/api/v1/batches/{bid}/qa"),
    ("GET", "/api/v1/batches/{bid}/qa/records"),
    ("POST", "/api/v1/batches/{bid}/papers/{pid}/card"),
    ("GET", "/api/v1/batches/{bid}/papers/{pid}/card"),
    ("GET", "/api/v1/batches/{bid}/papers/{pid}/card/export"),
    ("POST", "/api/v1/batches/{bid}/comparisons"),
    ("GET", "/api/v1/batches/{bid}/comparisons/{tid}"),
    ("GET", "/api/v1/batches/{bid}/comparisons/{tid}/export"),
    ("GET", "/api/v1/batches/{bid}/metadata"),
    ("PATCH", "/api/v1/batches/{bid}/papers/{pid}/metadata"),
    ("GET", "/api/v1/passage"),
    ("GET", "/api/v1/storage"),
    ("POST", "/api/v1/backup/export"),
    ("POST", "/api/v1/backup/import"),
    ("GET", "/api/v1/settings"),
    ("PATCH", "/api/v1/settings"),
    ("GET", "/api/v1/settings/model"),
    ("PUT", "/api/v1/settings/model"),
    ("DELETE", "/api/v1/settings/model"),
    ("POST", "/api/v1/settings/model/test"),
    ("GET", "/api/v1/diagnostics"),
    ("GET", "/api/v1/capabilities"),
    ("GET", "/api/v1/settings/lexicon"),
    ("POST", "/api/v1/settings/lexicon/entries"),
    ("PATCH", "/api/v1/settings/lexicon/entries/{eid}"),
    ("DELETE", "/api/v1/settings/lexicon/entries/{eid}"),
    ("GET", "/api/v1/settings/translation"),
    ("PATCH", "/api/v1/settings/translation"),
    ("POST", "/api/v1/translation/fill"),
    ("POST", "/api/v1/agent"),
    ("GET", "/api/v1/agent"),
    ("GET", "/api/v1/traces"),
    ("GET", "/api/v1/traces/{trace_id}"),
}

STATE = {}


def base_url():
    return "http://127.0.0.1:{}".format(STATE["port"])


def _decode(payload):
    if not payload:
        return {}
    return json.loads(payload.decode("utf-8"))


def _header(headers, name):
    for key, value in headers.items():
        if key.lower() == name.lower():
            return value
    return None


def call(method, path, body=None, headers=None, raw=None, content_type=None, timeout=30):
    data = raw
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        content_type = content_type or "application/json"
    request = urllib.request.Request(base_url() + path, data=data, method=method)
    if content_type:
        request.add_header("Content-Type", content_type)
    request.add_header("Origin", base_url())
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, _decode(response.read()), dict(response.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, _decode(exc.read()), dict(exc.headers)


def call_raw(method, path, timeout=30):
    request = urllib.request.Request(base_url() + path, method=method)
    request.add_header("Origin", base_url())
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, response.read(), dict(response.headers)


def raw_call(method, path, headers=None):
    merged = {
        "Host": "127.0.0.1:{}".format(STATE["port"]),
        "Connection": "close",
        "Origin": base_url(),
    }
    merged.update(headers or {})
    lines = ["{} {} HTTP/1.1".format(method, path)]
    lines.extend("{}: {}".format(key, value) for key, value in merged.items())
    request = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")
    chunks = []
    with socket.create_connection(("127.0.0.1", STATE["port"]), timeout=15) as sock:
        sock.sendall(request)
        while True:
            try:
                data = sock.recv(65536)
            except socket.timeout:
                break
            if not data:
                break
            chunks.append(data)
    return b"".join(chunks)


def parse_raw(response):
    head, _, body = response.partition(b"\r\n\r\n")
    status_line = head.split(b"\r\n")[0].decode("latin-1") if head else ""
    parts = status_line.split(" ")
    status = int(parts[1]) if len(parts) > 1 else 0
    return status, _decode(body)


def assert_ok(test, payload):
    test.assertIs(payload.get("ok"), True)
    meta = payload.get("meta") or {}
    test.assertIsInstance(meta.get("request_id"), str)
    test.assertGreaterEqual(len(meta["request_id"]), 8)
    test.assertIsInstance(meta.get("elapsed_ms"), int)
    test.assertGreaterEqual(meta["elapsed_ms"], 0)


def assert_error(test, payload, code):
    test.assertIs(payload.get("ok"), False)
    error = payload.get("error") or {}
    test.assertEqual(error.get("code"), code)
    test.assertIsInstance(error.get("message"), str)
    test.assertIn("detail", error)
    test.assertIsInstance(error.get("retryable"), bool)


def create_batch(topic="契约验收批次"):
    status, payload, _ = call("POST", "/api/v1/batches", {"topic": topic})
    if status != 200 or not payload.get("ok"):
        raise RuntimeError("创建批次失败: {} {}".format(status, payload))
    return payload["data"]["batch_id"]


def upload(bid, fixture_name, filename=None):
    with open(make_fixtures.path_for(fixture_name), "rb") as handle:
        data = handle.read()
    boundary = "----pr" + uuid.uuid4().hex
    name = filename or fixture_name
    head = (
        "--{}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{}\"\r\n"
        "Content-Type: application/pdf\r\n\r\n".format(boundary, name)
    ).encode("utf-8")
    tail = ("\r\n--{}--\r\n".format(boundary)).encode("utf-8")
    return call(
        "POST",
        "/api/v1/batches/{}/papers".format(bid),
        raw=head + data + tail,
        content_type="multipart/form-data; boundary=" + boundary,
    )


def upload_reparse(bid, pid, fixture_name):
    with open(make_fixtures.path_for(fixture_name), "rb") as handle:
        data = handle.read()
    boundary = "----pr" + uuid.uuid4().hex
    head = (
        "--{}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{}\"\r\n"
        "Content-Type: application/pdf\r\n\r\n".format(boundary, fixture_name)
    ).encode("utf-8")
    tail = ("\r\n--{}--\r\n".format(boundary)).encode("utf-8")
    return call(
        "POST",
        "/api/v1/batches/{}/papers/{}/reparse".format(bid, pid),
        raw=head + data + tail,
        content_type="multipart/form-data; boundary=" + boundary,
    )


def wait_task(task_id, timeout=60.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        status, payload, _ = call("GET", "/api/v1/tasks/" + task_id)
        if status == 200:
            last = payload["data"]
            if last.get("status") in ("completed", "failed"):
                return last
        time.sleep(0.05)
    raise AssertionError("任务未在超时内结束: {} {}".format(task_id, last))


def wait_paper(bid, pid, timeout=90.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        status, payload, _ = call("GET", "/api/v1/batches/{}/papers/{}".format(bid, pid))
        if status == 200:
            last = payload["data"]
            if last.get("status") in ("readable", "failed", "unsupported", "interrupted"):
                return last
        time.sleep(0.05)
    raise AssertionError("论文未在超时内结束解析: {} {} {}".format(bid, pid, last))


class _FakeModelHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        body = json.dumps({"choices": [{"message": {"content": "pong"}}]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        return


def fake_model_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeModelHandler)
    thread = threading.Thread(
        target=server.serve_forever, name="test-fake-model", daemon=True
    )
    thread.start()
    address = "http://127.0.0.1:{}/v1/chat/completions".format(
        server.server_address[1]
    )
    return server, thread, address


def _prepare_primary():
    bid = create_batch("接口契约主批次")
    pids = []
    for fixture in ("simple_en.pdf", "two_columns.pdf"):
        status, payload, _ = upload(bid, fixture)
        if status != 202:
            raise RuntimeError("上传失败: {} {} {}".format(fixture, status, payload))
        pid = payload["data"]["paper_id"]
        detail = wait_paper(bid, pid)
        if detail.get("status") != "readable":
            raise RuntimeError("论文不可读: {} {}".format(pid, detail.get("failure")))
        pids.append(pid)
    STATE["bid"] = bid
    STATE["pids"] = pids


def setUpModule():
    make_fixtures.ensure()
    STATE["tmp"] = tempfile.mkdtemp(prefix="pr_api_data_")
    STATE["out"] = tempfile.mkdtemp(prefix="pr_api_out_")
    STATE["old_dir"] = paths._DATA_DIR
    tasks.TASKS._tasks.clear()
    tasks.IDEMPOTENCY._data.clear()
    init_workspace(STATE["tmp"])
    STATE["server"] = AppServer(
        ("127.0.0.1", 0), handler.ApiHandler, static_version="test0001"
    )
    STATE["port"] = STATE["server"].server_address[1]
    STATE["thread"] = threading.Thread(
        target=STATE["server"].serve_forever, name="test-api-contract", daemon=True
    )
    STATE["thread"].start()
    _prepare_primary()


def tearDownModule():
    server = STATE.get("server")
    if server is not None:
        shutdown_gracefully(server, timeout=3.0)
    thread = STATE.get("thread")
    if thread is not None:
        thread.join(5.0)
    paths._DATA_DIR = STATE.get("old_dir")
    shutil.rmtree(STATE.get("tmp", ""), ignore_errors=True)
    shutil.rmtree(STATE.get("out", ""), ignore_errors=True)


class RouteTableTests(unittest.TestCase):
    def test_public_route_set_matches_design(self):
        actual = {(item["method"], item["path"]) for item in handler.route_table()}
        self.assertEqual(actual, EXPECTED_ROUTES)
        self.assertEqual(len(actual), len(EXPECTED_ROUTES))

    def test_internal_route_is_registered_but_hidden(self):
        hidden = [item for item in handler.route_table(include_internal=True) if item["internal"]]
        self.assertEqual(len(hidden), 2)
        self.assertEqual(
            {item["path"] for item in hidden},
            {"/api/v1/storage/records", "/api/v1/batches/{bid}/translations"},
        )
        self.assertEqual(
            handler.ROUTER.count(include_internal=True), len(EXPECTED_ROUTES) + 2
        )
        self.assertEqual(handler.ROUTER.count(), len(EXPECTED_ROUTES))

    def test_every_route_binds_to_a_handler(self):
        for route in handler.ROUTER._routes:
            method = getattr(handler.ApiHandler, "api_" + route.handler, None)
            self.assertTrue(callable(method), route.handler)


class EnvelopeContractTests(unittest.TestCase):
    def test_health_envelope_and_fields(self):
        status, payload, headers = call("GET", "/api/v1/health")
        self.assertEqual(status, 200)
        assert_ok(self, payload)
        data = payload["data"]
        self.assertEqual(
            set(data),
            {
                "version",
                "static_version",
                "started_at",
                "listen",
                "data_dir",
                "mode",
                "offline",
                "scale",
                "storage",
            },
        )
        self.assertEqual(data["version"], "1.0.0")
        self.assertEqual(data["static_version"], "test0001")
        self.assertEqual(data["listen"], "127.0.0.1:{}".format(STATE["port"]))
        self.assertIn(data["mode"], ("retrieval", "assist"))
        self.assertIsInstance(data["offline"], bool)
        self.assertGreaterEqual(data["scale"]["papers"], 2)
        self.assertEqual(
            set(data["storage"]), {"used_bytes", "limit_bytes", "ratio", "level"}
        )
        self.assertIn(data["storage"]["level"], ("normal", "warn", "blocked"))
        self.assertEqual(_header(headers, "X-Content-Type-Options"), "nosniff")
        self.assertEqual(_header(headers, "Cache-Control"), "no-store")
        self.assertIn("default-src 'self'", _header(headers, "Content-Security-Policy") or "")
        self.assertIn("charset=utf-8", _header(headers, "Content-Type") or "")

    def test_unknown_route_returns_404(self):
        status, payload, _ = call("GET", "/api/v1/not-exist")
        self.assertEqual(status, 404)
        assert_error(self, payload, "E_NOT_FOUND")

    def test_wrong_method_returns_405_with_allowed(self):
        status, payload, _ = call("POST", "/api/v1/health")
        self.assertEqual(status, 405)
        assert_error(self, payload, "E_NOT_FOUND")
        self.assertIn("GET", payload["error"]["detail"]["allowed"])

    def test_host_header_must_be_loopback(self):
        status, payload = parse_raw(
            raw_call("GET", "/api/v1/health", {"Host": "evil.example.com"})
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"]["code"], "E_ORIGIN_REJECTED")

    def test_cross_origin_rejected(self):
        status, payload = parse_raw(
            raw_call(
                "POST",
                "/api/v1/batches",
                {
                    "Origin": "http://evil.example.com",
                    "Content-Type": "application/json",
                    "Content-Length": "2",
                },
            )
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"]["code"], "E_ORIGIN_REJECTED")

    def test_request_body_over_limit_returns_413(self):
        status, payload = parse_raw(
            raw_call(
                "POST",
                "/api/v1/batches",
                {
                    "Content-Type": "application/json",
                    "Content-Length": str(1024 * 1024 + 1),
                },
            )
        )
        self.assertEqual(status, 413)
        self.assertEqual(payload["error"]["code"], "E_REQUEST_TOO_LARGE")

    def test_upload_without_file_part_returns_415(self):
        boundary = "----pr" + uuid.uuid4().hex
        body = (
            "--{}\r\nContent-Disposition: form-data; name=\"note\"\r\n\r\nx\r\n"
            "--{}--\r\n".format(boundary, boundary)
        ).encode("utf-8")
        status, payload, _ = call(
            "POST",
            "/api/v1/batches/{}/papers".format(STATE["bid"]),
            raw=body,
            content_type="multipart/form-data; boundary=" + boundary,
        )
        self.assertEqual(status, 415)
        assert_error(self, payload, "E_FILE_TYPE")

    def test_batch_topic_out_of_range_returns_400(self):
        for topic in ("   ", "主" * 51):
            status, payload, _ = call("POST", "/api/v1/batches", {"topic": topic})
            self.assertEqual(status, 400)
            assert_error(self, payload, "E_BATCH_LIMIT")

    def test_missing_confirm_returns_428(self):
        bid = create_batch("待确认批次")
        status, payload, _ = call("DELETE", "/api/v1/batches/" + bid)
        self.assertEqual(status, 428)
        assert_error(self, payload, "E_CONFIRM_REQUIRED")
        status, payload, _ = call("DELETE", "/api/v1/batches/" + bid + "?confirm=true")
        self.assertEqual(status, 200)
        assert_ok(self, payload)

    def test_path_traversal_batch_id_forbidden(self):
        status, payload, _ = call("GET", "/api/v1/batches/..%2F..%2Fconfig")
        self.assertEqual(status, 403)
        assert_error(self, payload, "E_PATH_FORBIDDEN")

    def test_invalid_json_body_returns_400(self):
        status, payload, _ = call(
            "POST",
            "/api/v1/batches",
            raw=b"{not json",
            content_type="application/json",
        )
        self.assertEqual(status, 400)
        assert_error(self, payload, "E_FIELD_INVALID")


class IdempotencyContractTests(unittest.TestCase):
    def test_replayed_key_returns_same_result(self):
        key = "idem-" + uuid.uuid4().hex
        first_status, first, _ = call(
            "POST", "/api/v1/batches", {"topic": "幂等批次"}, headers={"Idempotency-Key": key}
        )
        second_status, second, _ = call(
            "POST", "/api/v1/batches", {"topic": "幂等批次"}, headers={"Idempotency-Key": key}
        )
        self.assertEqual(first_status, 200)
        self.assertEqual(second_status, 200)
        assert_ok(self, first)
        assert_ok(self, second)
        bid = first["data"]["batch_id"]
        self.assertEqual(second["data"]["batch_id"], bid)
        self.assertNotIn("replayed", first["data"])
        self.assertIs(second["data"].get("replayed"), True)
        _, listing, _ = call("GET", "/api/v1/batches")
        ids = [item["batch_id"] for item in listing["data"]["items"]]
        self.assertEqual(ids.count(bid), 1)
        status, _, _ = call("DELETE", "/api/v1/batches/" + bid + "?confirm=true")
        self.assertEqual(status, 200)

    def test_oversized_idempotency_key_rejected(self):
        status, payload, _ = call(
            "POST",
            "/api/v1/batches",
            {"topic": "幂等键超长"},
            headers={"Idempotency-Key": "x" * 129},
        )
        self.assertEqual(status, 400)
        assert_error(self, payload, "E_FIELD_INVALID")


class IngestContractTests(unittest.TestCase):
    def test_upload_returns_202_and_task_completes(self):
        bid = create_batch("上传契约批次")
        status, payload, _ = upload(bid, "simple_en.pdf")
        self.assertEqual(status, 202)
        assert_ok(self, payload)
        data = payload["data"]
        self.assertEqual(set(data), {"paper_id", "duplicated", "status", "task_id"})
        self.assertIs(data["duplicated"], False)
        self.assertEqual(data["status"], "parsing")
        self.assertTrue(data["task_id"].startswith("k_"))
        task = wait_task(data["task_id"])
        self.assertEqual(task["status"], "completed")
        self.assertEqual(
            set(task),
            {
                "task_id",
                "type",
                "paper_id",
                "status",
                "created_at",
                "started_at",
                "finished_at",
                "error",
                "result",
                "retry",
                "progress",
            },
        )
        detail = wait_paper(bid, data["paper_id"])
        self.assertEqual(detail["status"], "readable")
        self.assertEqual(detail["pages"], 1)
        self.assertEqual(
            set(detail["progress"]),
            {"page_done", "total_pages", "elapsed_ms", "stage"},
        )
        status, _, _ = call("DELETE", "/api/v1/batches/" + bid + "?confirm=true")
        self.assertEqual(status, 200)

    def test_duplicate_upload_is_deduplicated(self):
        status, payload, _ = upload(STATE["bid"], "simple_en.pdf")
        self.assertEqual(status, 200)
        assert_ok(self, payload)
        data = payload["data"]
        self.assertIs(data["duplicated"], True)
        self.assertIsNone(data["task_id"])
        self.assertEqual(data["paper_id"], STATE["pids"][0])

    def test_missing_task_returns_404(self):
        status, payload, _ = call("GET", "/api/v1/tasks/k_notexist")
        self.assertEqual(status, 404)
        assert_error(self, payload, "E_NOT_FOUND")


class ReadModelContractTests(unittest.TestCase):
    def test_batch_list_and_detail(self):
        status, listing, _ = call("GET", "/api/v1/batches")
        self.assertEqual(status, 200)
        assert_ok(self, listing)
        self.assertEqual(listing["data"]["count"], len(listing["data"]["items"]))
        status, detail, _ = call("GET", "/api/v1/batches/" + STATE["bid"])
        self.assertEqual(status, 200)
        data = detail["data"]
        self.assertEqual(data["batch_id"], STATE["bid"])
        self.assertEqual(data["paper_count"], 2)
        self.assertEqual([paper["paper_id"] for paper in data["papers"]], STATE["pids"])
        self.assertEqual(set(data["papers"][0]["progress"]), {
            "page_done",
            "total_pages",
            "elapsed_ms",
            "stage",
        })

    @with_reading_model
    def test_qa_returns_evidence_envelope(self):
        status, payload, _ = call(
            "POST",
            "/api/v1/batches/{}/qa".format(STATE["bid"]),
            {
                "question": "reading assistants locate evidence across papers",
                "paper_ids": [STATE["pids"][0]],
            },
        )
        self.assertEqual(status, 200)
        assert_ok(self, payload)
        data = payload["data"]
        self.assertTrue(
            {
                "mode",
                "degraded",
                "scope",
                "groups",
                "points",
                "citations",
                "notice",
                "record_id",
            }
            <= set(data)
        )
        if "translation_summary" in data:
            self.assertIn("total", data["translation_summary"])
        self.assertEqual(data["mode"], "model_reading")
        self.assertIs(data["degraded"], False)
        self.assertEqual(data["scope"]["papers"], [STATE["pids"][0]])
        self.assertIn(data["scope"]["determination"], ("hit", "out_of_scope"))
        self.assertTrue(data["record_id"].startswith("q_"))
        if data["scope"]["determination"] == "hit":
            self.assertGreaterEqual(len(data["citations"]), 1)
            for citation in data["citations"]:
                self.assertTrue(
                    {"paper_id", "page", "para", "quote", "verified", "label"}
                    <= set(citation)
                )
                if "translation_status" in citation:
                    self.assertIn(
                        citation["translation_status"],
                        ("ok", "pending", "failed", "timeout", "quota_exceeded", "absent", "skipped"),
                    )
                self.assertIs(citation["verified"], True)
                self.assertLessEqual(len(citation["quote"]), 200)

    @with_reading_model
    def test_chinese_question_returns_structured_result(self):
        status, payload, _ = call(
            "POST",
            "/api/v1/batches/{}/qa".format(STATE["bid"]),
            {
                "question": "这些论文使用了哪些数据集和方法",
                "paper_ids": [STATE["pids"][0]],
            },
        )
        self.assertEqual(status, 200)
        assert_ok(self, payload)
        data = payload["data"]
        self.assertEqual(data["mode"], "model_reading")
        self.assertIn(data["scope"]["determination"], ("hit", "out_of_scope"))
        self.assertIsInstance(data["groups"], list)
        self.assertTrue(data["record_id"].startswith("q_"))
        for citation in data["citations"]:
            self.assertIs(citation["verified"], True)

    def test_qa_out_of_scope_request_rejected_with_200(self):
        status, payload, _ = call(
            "POST",
            "/api/v1/batches/{}/qa".format(STATE["bid"]),
            {"question": "请帮我写正文"},
        )
        self.assertEqual(status, 200)
        assert_error(self, payload, "E_OUT_OF_SCOPE")

    def test_qa_invalid_input_returns_400(self):
        status, payload, _ = call(
            "POST", "/api/v1/batches/{}/qa".format(STATE["bid"]), {"question": "   "}
        )
        self.assertEqual(status, 400)
        assert_error(self, payload, "E_QA_INPUT")

    def test_qa_unreadable_paper_returns_409(self):
        status, payload, _ = call(
            "POST",
            "/api/v1/batches/{}/qa".format(STATE["bid"]),
            {"question": "数据集是什么", "paper_ids": ["P9"]},
        )
        self.assertEqual(status, 409)
        assert_error(self, payload, "E_PAPER_NOT_READY")

    def test_qa_records_listing(self):
        status, payload, _ = call(
            "GET", "/api/v1/batches/{}/qa/records?limit=10".format(STATE["bid"])
        )
        self.assertEqual(status, 200)
        assert_ok(self, payload)
        self.assertEqual(payload["data"]["count"], len(payload["data"]["items"]))

    @with_reading_model
    def test_card_generation_and_export(self):
        path = "/api/v1/batches/{}/papers/{}/card".format(STATE["bid"], STATE["pids"][0])
        status, payload, _ = call("POST", path, {"force_regenerate": True})
        self.assertEqual(status, 202)
        assert_ok(self, payload)
        task = wait_task(payload["data"]["task_id"])
        self.assertEqual(task["status"], "completed")
        status, payload, _ = call("GET", path)
        self.assertEqual(status, 200)
        card = payload["data"]
        self.assertEqual(card["status"], "valid")
        self.assertEqual(card["header"]["paper_id"], STATE["pids"][0])
        self.assertEqual(
            [section["name"] for section in card["sections"]],
            list(thresholds.COLUMN_ORDER),
        )
        for section in card["sections"]:
            self.assertGreaterEqual(len(section["items"]), 1)
        status, body, headers = call_raw("GET", path + "/export")
        self.assertEqual(status, 200)
        self.assertIn("text/markdown", _header(headers, "Content-Type") or "")
        self.assertIn("card-", _header(headers, "Content-Disposition") or "")
        self.assertIn("速读卡", body.decode("utf-8"))

    @with_reading_model
    def test_comparison_generation_and_export(self):
        path = "/api/v1/batches/{}/comparisons".format(STATE["bid"])
        status, payload, _ = call("POST", path, {"paper_ids": STATE["pids"]})
        self.assertEqual(status, 202)
        assert_ok(self, payload)
        task = wait_task(payload["data"]["task_id"])
        self.assertEqual(task["status"], "completed")
        tid = task["result"]["table_id"]
        detail_path = "/api/v1/batches/{}/comparisons/{}".format(STATE["bid"], tid)
        status, payload, _ = call("GET", detail_path)
        self.assertEqual(status, 200)
        table = payload["data"]
        self.assertEqual(table["table_id"], tid)
        self.assertEqual(len(table["rows"]), 4)
        self.assertEqual(len(table["columns"]), 2)
        self.assertEqual(table["dimensions"], ["method", "dataset", "metric", "conclusion"])
        status, body, headers = call_raw("GET", detail_path + "/export")
        self.assertEqual(status, 200)
        self.assertIn("comparison-", _header(headers, "Content-Disposition") or "")
        self.assertIn("对比表", body.decode("utf-8"))

    def test_comparison_rejects_single_paper(self):
        status, payload, _ = call(
            "POST",
            "/api/v1/batches/{}/comparisons".format(STATE["bid"]),
            {"paper_ids": [STATE["pids"][0]]},
        )
        self.assertEqual(status, 400)
        assert_error(self, payload, "E_BATCH_LIMIT")

    def test_metadata_query_and_patch(self):
        status, payload, _ = call(
            "GET", "/api/v1/batches/{}/metadata?q=Reading".format(STATE["bid"])
        )
        self.assertEqual(status, 200)
        assert_ok(self, payload)
        self.assertEqual(
            set(payload["data"]), {"items", "total", "limit", "offset"}
        )
        status, payload, _ = call(
            "PATCH",
            "/api/v1/batches/{}/papers/{}/metadata".format(STATE["bid"], STATE["pids"][0]),
            {"fields": {"year": 2024, "title": "契约验收标题"}},
        )
        self.assertEqual(status, 200)
        meta = payload["data"]["meta"]
        self.assertEqual(meta["year"], 2024)
        self.assertEqual(meta["title"], "契约验收标题")
        self.assertEqual(meta["sources"]["year"], "user")
        status, payload, _ = call(
            "PATCH",
            "/api/v1/batches/{}/papers/{}/metadata".format(STATE["bid"], STATE["pids"][0]),
            {"fields": {"unknown": "x"}},
        )
        self.assertEqual(status, 400)
        assert_error(self, payload, "E_FIELD_INVALID")

    def test_passage_lookup(self):
        query = "?batch={}&paper={}&page=1&para=1".format(STATE["bid"], STATE["pids"][0])
        status, payload, _ = call("GET", "/api/v1/passage" + query)
        self.assertEqual(status, 200)
        data = payload["data"]
        self.assertGreater(len(data["text"]), 0)
        self.assertEqual(data["label"], "{} · 第 1 页 · 第 1 段".format(STATE["pids"][0]))
        self.assertEqual(data["page"], 1)
        self.assertEqual(data["para"], 1)
        out_of_range = "?batch={}&paper={}&page=9&para=1".format(
            STATE["bid"], STATE["pids"][0]
        )
        status, payload, _ = call("GET", "/api/v1/passage" + out_of_range)
        self.assertEqual(status, 404)
        assert_error(self, payload, "E_NOT_FOUND")

    def test_storage_snapshot(self):
        status, payload, _ = call("GET", "/api/v1/storage")
        self.assertEqual(status, 200)
        data = payload["data"]
        for field in (
            "used_bytes",
            "limit_bytes",
            "ratio",
            "level",
            "by_batch",
            "logs_bytes",
            "quarantine_bytes",
            "disk_free_bytes",
            "translation_cache",
            "cached_at",
        ):
            self.assertIn(field, data)
        self.assertIn("bytes", data["translation_cache"])
        self.assertIn("by_batch", data["translation_cache"])
        self.assertGreaterEqual(data["used_bytes"], 1)
        self.assertEqual(data["limit_bytes"], 2 * 1024 * 1024 * 1024)

    def test_task_listing(self):
        status, payload, _ = call("GET", "/api/v1/tasks")
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["count"], len(payload["data"]["items"]))


class SettingsContractTests(unittest.TestCase):
    def test_settings_read_and_offline_switch(self):
        call("PATCH", "/api/v1/settings", {"offline": True})
        status, payload, _ = call("GET", "/api/v1/settings")
        self.assertEqual(status, 200)
        data = payload["data"]
        self.assertEqual(
            set(data),
            {
                "offline",
                "mode",
                "translation_enabled",
                "version",
                "static_version",
                "model",
                "limits",
            },
        )
        self.assertIs(data["translation_enabled"], True)
        self.assertEqual(data["limits"]["max_batch_papers"], 5)
        self.assertNotIn("credential", data["model"])
        status, payload, _ = call("PATCH", "/api/v1/settings", {"offline": False})
        self.assertEqual(status, 428)
        assert_error(self, payload, "E_CONFIRM_REQUIRED")
        status, payload, _ = call(
            "PATCH", "/api/v1/settings", {"offline": False, "confirm": True}
        )
        self.assertEqual(status, 200)
        self.assertIs(payload["data"]["offline"], False)
        self.assertTrue(payload["data"]["notice"])
        status, payload, _ = call("PATCH", "/api/v1/settings", {"offline": True})
        self.assertIs(payload["data"]["offline"], True)
        self.assertEqual(payload["data"]["mode"], "retrieval")

    def test_settings_rejects_missing_offline_field(self):
        status, payload, _ = call("PATCH", "/api/v1/settings", {})
        self.assertEqual(status, 400)
        assert_error(self, payload, "E_FIELD_INVALID")

    def test_model_config_masks_credential(self):
        status, payload, _ = call(
            "PUT",
            "/api/v1/settings/model",
            {
                "address": "http://127.0.0.1:11434/v1",
                "credential": "sk-live-abcdef123456",
                "model": "qwen2.5",
            },
        )
        self.assertEqual(status, 200)
        data = payload["data"]
        self.assertIs(data["has_credential"], True)
        self.assertIn("****", data["credential_masked"])
        self.assertNotIn("abcdef123456", json.dumps(payload, ensure_ascii=False))
        status, listing, _ = call("GET", "/api/v1/settings/model")
        self.assertEqual(status, 200)
        self.assertNotIn("sk-live-abcdef123456", json.dumps(listing, ensure_ascii=False))
        status, payload, _ = call("DELETE", "/api/v1/settings/model")
        self.assertEqual(status, 200)
        self.assertIs(payload["data"]["model"]["has_credential"], False)

    def test_model_test_blocked_while_offline(self):
        call("PATCH", "/api/v1/settings", {"offline": True})
        status, payload, _ = call("POST", "/api/v1/settings/model/test")
        self.assertEqual(status, 409)
        assert_error(self, payload, "E_OFFLINE_BLOCKED")

    def test_diagnostics_has_no_sensitive_payload(self):
        status, payload, _ = call("GET", "/api/v1/diagnostics")
        self.assertEqual(status, 200)
        data = payload["data"]
        self.assertEqual(set(data), {"version", "time", "error_codes", "data_scale"})
        self.assertEqual(len(data["error_codes"]), len(ERROR_CODES))
        self.assertEqual(set(data["data_scale"]), {"batches", "papers", "cards", "tables"})
        self.assertNotIn("credential", json.dumps(payload, ensure_ascii=False))


    def test_model_enabled_requires_offline_off_and_successful_test(self):
        server, thread, address = fake_model_server()
        try:
            call("PATCH", "/api/v1/settings", {"offline": True})
            status, payload, _ = call(
                "PUT", "/api/v1/settings/model", {"address": address, "model": "fake"}
            )
            self.assertEqual(status, 200)
            self.assertIs(payload["data"]["enabled"], False)
            call("PATCH", "/api/v1/settings", {"offline": False, "confirm": True})
            status, payload, _ = call("GET", "/api/v1/settings")
            self.assertIs(payload["data"]["model"]["enabled"], False)
            status, payload, _ = call("POST", "/api/v1/settings/model/test")
            self.assertEqual(status, 200)
            self.assertIs(payload["data"]["ok"], True)
            status, payload, _ = call("GET", "/api/v1/settings")
            self.assertIs(payload["data"]["model"]["enabled"], True)
            call("PATCH", "/api/v1/settings", {"offline": True})
            status, payload, _ = call("GET", "/api/v1/settings")
            self.assertIs(payload["data"]["model"]["enabled"], False)
        finally:
            call("PATCH", "/api/v1/settings", {"offline": True})
            call("DELETE", "/api/v1/settings/model")
            server.shutdown()
            server.server_close()
            thread.join(5.0)

    def test_model_test_without_address_reports_failure(self):
        call("DELETE", "/api/v1/settings/model")
        call("PATCH", "/api/v1/settings", {"offline": False, "confirm": True})
        try:
            status, payload, _ = call("POST", "/api/v1/settings/model/test")
            self.assertEqual(status, 200)
            self.assertIs(payload["data"]["ok"], False)
            self.assertEqual(payload["data"]["code"], "E_MODEL_UNAVAILABLE")
        finally:
            call("PATCH", "/api/v1/settings", {"offline": True})


class BackupContractTests(unittest.TestCase):
    def test_backup_export_and_import(self):
        target = os.path.join(STATE["out"], "workspace-backup.zip")
        status, payload, _ = call(
            "POST", "/api/v1/backup/export", {"target_path": target}
        )
        self.assertEqual(status, 202)
        assert_ok(self, payload)
        task = wait_task(payload["data"]["task_id"])
        self.assertEqual(task["status"], "completed")
        self.assertTrue(os.path.isfile(target))
        status, payload, _ = call(
            "POST",
            "/api/v1/backup/export",
            {"target_path": os.path.join(STATE["tmp"], "inner.zip")},
        )
        self.assertEqual(status, 403)
        assert_error(self, payload, "E_PATH_FORBIDDEN")
        status, payload, _ = call(
            "POST",
            "/api/v1/backup/import",
            {"source_path": target, "strategy": "replace", "confirm": True},
        )
        self.assertEqual(status, 202)
        assert_ok(self, payload)
        task = wait_task(payload["data"]["task_id"], timeout=90.0)
        self.assertEqual(task["status"], "completed")
        self.assertGreaterEqual(task["result"]["papers"], 2)

    def test_backup_import_requires_confirm(self):
        status, payload, _ = call(
            "POST",
            "/api/v1/backup/import",
            {"source_path": os.path.join(STATE["out"], "workspace-backup.zip")},
        )
        self.assertEqual(status, 428)
        assert_error(self, payload, "E_CONFIRM_REQUIRED")


class LifecycleContractTests(unittest.TestCase):
    def test_reparse_remove_and_delete(self):
        bid = create_batch("生命周期批次")
        status, payload, _ = upload(bid, "simple_en.pdf")
        self.assertEqual(status, 202)
        pid = payload["data"]["paper_id"]
        self.assertEqual(wait_paper(bid, pid)["status"], "readable")

        reparse = "/api/v1/batches/{}/papers/{}/reparse".format(bid, pid)
        before = call("GET", "/api/v1/batches/{}/papers/{}".format(bid, pid))[1]["data"]
        tasks_before = call("GET", "/api/v1/tasks")[1]["data"]["count"]
        status, payload, _ = call("POST", reparse)
        self.assertEqual(status, 415)
        assert_error(self, payload, "E_FILE_TYPE")
        self.assertIn("重新提供原 PDF", (payload["error"].get("detail") or ""))
        after = call("GET", "/api/v1/batches/{}/papers/{}".format(bid, pid))[1]["data"]
        self.assertEqual(after["version"], before["version"])
        self.assertEqual(after["status"], before["status"])
        tasks_after = call("GET", "/api/v1/tasks")[1]["data"]["count"]
        self.assertEqual(tasks_after, tasks_before)

        status, payload, _ = upload_reparse(bid, pid, "simple_en.pdf")
        self.assertEqual(status, 202)
        task = wait_task(payload["data"]["task_id"])
        self.assertEqual(task["status"], "completed")
        self.assertEqual(task["result"]["paper_id"], pid)
        self.assertEqual(task["result"]["version"], 2)
        status, payload, _ = call("GET", "/api/v1/batches/{}/papers/{}".format(bid, pid))
        self.assertEqual(payload["data"]["version"], 2)

        status, payload, _ = call("GET", "/api/v1/batches/{}/papers/P9".format(bid))
        self.assertEqual(status, 404)
        status, payload, _ = call("POST", "/api/v1/batches/{}/papers/P9/reparse".format(bid))
        self.assertEqual(status, 404)

        paper_path = "/api/v1/batches/{}/papers/{}".format(bid, pid)
        status, payload, _ = call("DELETE", paper_path)
        self.assertEqual(status, 428)
        assert_error(self, payload, "E_CONFIRM_REQUIRED")
        status, payload, _ = call("DELETE", paper_path, body={"confirm": True})
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["removed"], pid)
        status, _, _ = call("GET", paper_path)
        self.assertEqual(status, 404)

        batch_path = "/api/v1/batches/" + bid
        status, payload, _ = call("DELETE", batch_path)
        self.assertEqual(status, 428)
        status, payload, _ = call("DELETE", batch_path + "?confirm=true")
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["deleted"], bid)
        status, _, _ = call("GET", batch_path)
        self.assertEqual(status, 404)

    @with_reading_model
    def test_reparse_with_file_invalidates_dependents(self):
        bid = create_batch("重解析失效联动批次")
        status, payload, _ = upload(bid, "simple_en.pdf")
        pid = payload["data"]["paper_id"]
        self.assertEqual(wait_paper(bid, pid)["status"], "readable")
        status, payload, _ = call(
            "POST", "/api/v1/batches/{}/papers/{}/card".format(bid, pid)
        )
        self.assertEqual(status, 202)
        card_task = wait_task(payload["data"]["task_id"])
        self.assertEqual(card_task["status"], "completed")
        card_id = card_task["result"]["card_id"]

        status, payload, _ = upload_reparse(bid, pid, "simple_en.pdf")
        self.assertEqual(status, 202)
        task = wait_task(payload["data"]["task_id"])
        self.assertEqual(task["status"], "completed")
        self.assertEqual(task["result"]["version"], 2)
        status, payload, _ = call(
            "GET", "/api/v1/batches/{}/papers/{}/card".format(bid, pid)
        )
        if status == 200:
            self.assertEqual(payload["data"]["status"], "invalidated")
            self.assertEqual(payload["data"].get("invalidated_reason"), "paper_reparsed")

        status, payload, _ = call("GET", "/api/v1/batches/{}/papers/{}".format(bid, pid))
        self.assertEqual(payload["data"]["version"], 2)
        self.assertEqual(payload["data"]["status"], "readable")
        self.assertIn("layout_stats", payload["data"])

        call("DELETE", "/api/v1/batches/" + bid + "?confirm=true")

    def test_reupload_duplicated_returns_reparse_hint(self):
        bid = create_batch("幂等提示批次")
        status, payload, _ = upload(bid, "simple_en.pdf")
        pid = payload["data"]["paper_id"]
        self.assertEqual(wait_paper(bid, pid)["status"], "readable")
        status, payload, _ = upload(bid, "simple_en.pdf")
        self.assertEqual(status, 200)
        data = payload["data"]
        self.assertIs(data["duplicated"], True)
        self.assertEqual(data["paper_id"], pid)
        self.assertIn("reparse_hint", data)
        self.assertIn("重新解析", data["reparse_hint"])
        status, payload, _ = call("GET", "/api/v1/batches/" + bid)
        self.assertEqual(len(payload["data"]["papers"]), 1)
        call("DELETE", "/api/v1/batches/" + bid + "?confirm=true")


class PaperSourceContractTests(unittest.TestCase):
    def test_paper_source_returns_pdf_bytes(self):
        pid = STATE["pids"][0]
        status, body, headers = call_raw(
            "GET",
            "/api/v1/batches/{}/papers/{}/source".format(STATE["bid"], pid),
        )
        self.assertEqual(status, 200)
        self.assertIn("application/pdf", _header(headers, "Content-Type") or "")
        self.assertEqual(bytes(body[:5]), b"%PDF-")

    def test_paper_source_missing_returns_404(self):
        bid = create_batch("原文缺失契约批次")
        status, payload, _ = call(
            "GET", "/api/v1/batches/{}/papers/{}/source".format(bid, "P1")
        )
        self.assertEqual(status, 404)
        assert_error(self, payload, "E_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
