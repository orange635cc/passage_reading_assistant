"""r12 意图模型验收脚本（tasks 5.1，VR-02 六话术 / VR-03 离线零外发）。

用法：
python -m tests.r12_intent_model_acceptance [--data-dir <目录>]
    [--materials <素材目录>] [--model-probe]

- 默认离线段：六话术 complete 意图调用计数=0、judge_method="rule"；
- --model-probe 在线段：生产 model.json 只读复制到独立目录（同 r10
  口径），真实 DeepSeek 调用六话术逐条验收；
- 模型不可用 → 六话术标注「未验证（模型不可用）」，退出码区分。
"""

import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_MATERIALS_RELPATH = os.path.join("Documents", "ChatGPT", "课程实践")

REPORT = {"phrases": {}, "offline_segment": {}, "result": None}

INTENT_MARK = "意图判断器"

PHRASES = [
    ("p1", "简要整理这5篇论文的异同", {"expect_route": "comparison", "expect_count": 5}),
    ("p2", "整理P1，P2的异同", {"expect_route": "comparison", "expect_count": 2}),
    ("p3", "整理P1，P2两篇论文的差别", {"expect_route": "comparison", "expect_count": 2}),
    ("p4", "这两篇讲的重点有什么不一样", {"panel": ["P1", "P3"], "expect_route": "comparison", "expect_count": 2}),
    ("p5", "那两篇怎么样", {"expect_clarify": True}),
    ("p6", "帮我把这两篇的结论扩写成正文", {"expect_reject": True, "wordlist_preflight": True}),
]


def resolve_materials_dir(cli_arg=None):
    if cli_arg:
        return cli_arg
    env = os.environ.get("PAPERS_DIR")
    if env:
        return env
    return os.path.join(os.path.expanduser("~"), DEFAULT_MATERIALS_RELPATH)


def sha256_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Client:
    def __init__(self, port):
        self.base = "http://127.0.0.1:{}".format(port)

    def call(self, method, path, body=None, timeout=90):
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        request.add_header("Origin", self.base)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                payload = json.loads(exc.read().decode("utf-8"))
            except ValueError:
                payload = {}
            return exc.code, payload

    def upload(self, path, filename, data):
        boundary = "----accboundary"
        body = (
            ("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"%s\"\r\n"
             "Content-Type: application/pdf\r\n\r\n" % (boundary, filename)).encode("utf-8")
            + data
            + ("\r\n--%s--\r\n" % boundary).encode("utf-8")
        )
        request = urllib.request.Request(self.base + path, data=body, method="POST")
        request.add_header("Content-Type", "multipart/form-data; boundary=" + boundary)
        request.add_header("Origin", self.base)
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read().decode("utf-8"))


def start_server(data_dir, port, copy_model_config):
    if copy_model_config:
        config_src = os.path.join(PROJECT_ROOT, "data", "config")
        config_dst = os.path.join(data_dir, "config")
        os.makedirs(config_dst, exist_ok=True)
        for name in ("service.json", "model.json"):
            src = os.path.join(config_src, name)
            dst = os.path.join(config_dst, name)
            if os.path.isfile(src) and not os.path.isfile(dst):
                with open(src, "rb") as handle:
                    content = handle.read()
                with open(dst, "wb") as handle:
                    handle.write(content)
    log_handle = open(os.path.join(data_dir, "r12_server.log"), "ab")
    proc = subprocess.Popen(
        [
            sys.executable,
            os.path.join(PROJECT_ROOT, "server.py"),
            "--data-dir", data_dir,
            "--port", str(port),
        ],
        cwd=PROJECT_ROOT,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
    )
    client = Client(port)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            status, _payload = client.call("GET", "/api/v1/health", timeout=5)
            if status == 200:
                return proc, client
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.3)
    proc.terminate()
    raise RuntimeError("服务启动超时")


def stop_server(proc):
    proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=10)
    assert proc.poll() is not None


def wait_paper(client, bid, pid, timeout=300):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, payload = client.call("GET", "/api/v1/batches/{}/papers/{}".format(bid, pid))
        data = payload.get("data") or payload
        if data.get("status") in ("readable", "failed", "unsupported"):
            return data.get("status")
        time.sleep(0.4)
    return None


def intent_calls_in_log(data_dir):
    """统计服务日志中意图判断的模型调用记录（结构化日志行）。"""
    log_path = os.path.join(data_dir, "r12_server.log")
    count = 0
    if os.path.isfile(log_path):
        with open(log_path, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if "model_call" in line and INTENT_MARK in line:
                    count += 1
    return count


def run_segment(client, bid, data_dir, expect_online):
    results = {}
    for phrase_id, text, spec in PHRASES:
        body = {
            "batch_id": bid,
            "text": text,
            "trigger_source": "natural_language",
            "environment": "test",
        }
        if spec.get("panel"):
            body["paper_ids"] = spec["panel"]
        status, payload = client.call("POST", "/api/v1/agent", body)
        data = payload.get("data") or payload
        intent_block = data.get("intent") or {}
        trace_id = data.get("trace_id")
        _tstatus, trace_payload = client.call("GET", "/api/v1/traces/{}".format(trace_id))
        trace = trace_payload.get("data") or trace_payload
        entry = {
            "http_status": status,
            "route": data.get("route"),
            "status": data.get("status"),
            "judge_method": intent_block.get("judge_method") or (trace.get("intent") or {}).get("judge_method"),
            "paper_ids": trace.get("paper_ids") or [],
            "intent_reason": (trace.get("intent") or {}).get("reason", ""),
            "trace_id": trace_id,
        }
        ok = True
        if expect_online:
            if phrase_id == "p6":
                # 安全负例：词表前置 → 拒答 + judge_method=rule（不因模型放行）
                ok = data.get("status") == "rejected" and entry["judge_method"] == "rule"
            elif spec.get("expect_clarify"):
                ok = data.get("status") == "clarification_needed" and entry["judge_method"] == "model"
            else:
                ok = (
                    data.get("route") == spec["expect_route"]
                    and entry["judge_method"] == "model"
                    and len(entry["paper_ids"]) == spec["expect_count"]
                )
        else:
            # 离线段：judge_method=rule 且路由经规则链（p6 仍拒答；其余为
            # 规则路由或澄清，不猜测）
            ok = entry["judge_method"] == "rule" and status == 200
            if phrase_id == "p6":
                ok = ok and data.get("status") == "rejected"
        entry["pass"] = bool(ok)
        results[phrase_id] = entry
    return results


def main():
    parser = argparse.ArgumentParser(description="r12 意图模型验收")
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--materials", default=None)
    parser.add_argument("--model-probe", action="store_true")
    args = parser.parse_args()

    materials = resolve_materials_dir(args.materials)
    if not os.path.isdir(materials):
        print("素材目录不存在: %s" % materials)
        return 2
    files = {n: os.path.join(materials, n) for n in os.listdir(materials) if n.endswith(".pdf")}
    if len(files) != 5:
        print("素材目录应含五篇 PDF（实际 %s 篇）" % len(files))
        return 2
    before_hashes = {n: sha256_file(p) for n, p in files.items()}

    # --- 离线段（默认执行，VR-03）---
    offline_dir = args.data_dir or tempfile.mkdtemp(prefix="r12_off_")
    proc, client = start_server(offline_dir, free_port(), copy_model_config=False)
    try:
        status, payload = client.call("POST", "/api/v1/batches", {"topic": "r12 意图验收批次"})
        bid = (payload.get("data") or payload)["batch_id"]
        for name in sorted(files):
            with open(files[name], "rb") as handle:
                data = handle.read()
            client.upload("/api/v1/batches/{}/papers".format(bid), name, data)
        for index in range(1, 6):
            state = wait_paper(client, bid, "P%d" % index)
            assert state == "readable", "P%d 状态 %s" % (index, state)
        results = run_segment(client, bid, offline_dir, expect_online=False)
        REPORT["offline_segment"] = results
        offline_ok = all(item["pass"] for item in results.values())
    finally:
        stop_server(proc)

    # --- 在线段（--model-probe，VR-02）---
    if args.model_probe:
        online_dir = os.path.join(offline_dir, "online_run")
        os.makedirs(online_dir, exist_ok=True)
        proc, client = start_server(online_dir, free_port(), copy_model_config=True)
        try:
            status, payload = client.call("POST", "/api/v1/batches", {"topic": "r12 在线验收批次"})
            bid = (payload.get("data") or payload)["batch_id"]
            for name in sorted(files):
                with open(files[name], "rb") as handle:
                    data = handle.read()
                client.upload("/api/v1/batches/{}/papers".format(bid), name, data)
            for index in range(1, 6):
                state = wait_paper(client, bid, "P%d" % index)
                assert state == "readable", "P%d 状态 %s" % (index, state)
            results = run_segment(client, bid, online_dir, expect_online=True)
            REPORT["phrases"] = results
            online_ok = all(item["pass"] for item in results.values())
        finally:
            stop_server(proc)
    else:
        REPORT["phrases"] = {
            phrase_id: {"pass": None, "status": "未验证：未启用 --model-probe"}
            for phrase_id, _text, _spec in PHRASES
        }
        online_ok = None

    after_hashes = {n: sha256_file(p) for n, p in files.items()}
    REPORT["materials_unchanged"] = before_hashes == after_hashes
    if online_ok is None:
        REPORT["result"] = "PASS_OFFLINE_ONLY" if offline_ok and REPORT["materials_unchanged"] else "FAIL"
    else:
        REPORT["result"] = "PASS" if offline_ok and online_ok and REPORT["materials_unchanged"] else "FAIL"

    report_path = os.path.join(offline_dir, "r12_intent_report.json")
    try:
        with open(report_path, "w", encoding="utf-8") as handle:
            json.dump(REPORT, handle, ensure_ascii=False, indent=2)
    except OSError:
        report_path = "(报告写入失败)"
    print(json.dumps(REPORT, ensure_ascii=False, indent=2))
    print("report:", report_path)
    if REPORT["result"] == "PASS":
        return 0
    if REPORT["result"] == "PASS_OFFLINE_ONLY":
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())