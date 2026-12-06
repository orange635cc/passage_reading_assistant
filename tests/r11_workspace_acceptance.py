"""r11 L3：HTTP 双批次隔离验收（tasks 8.3，V-R11-1/5/7/8/12 自动化项）。

以子进程起独立数据目录服务，A/B 两批次实测隔离：updated_at 隔离、
任务归属（trace 的 batch_id）、双路径同源（有效卡唯一）、越界拒答。
素材只读（SHA-256 前后比对）。

用法：python -m tests.r11_workspace_acceptance [--data-dir <目录>] [--materials <素材目录>]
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

REPORT = {"steps": {}, "result": None}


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


def start_server(data_dir, port):
    log_handle = open(os.path.join(data_dir, "r11_server.log"), "ab")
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


def wait_task(client, task_id, timeout=300):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, payload = client.call("GET", "/api/v1/tasks/{}".format(task_id))
        data = payload.get("data") or payload
        if data.get("status") in ("completed", "failed"):
            return data
        time.sleep(0.4)
    return None


def main():
    parser = argparse.ArgumentParser(description="r11 双批次隔离验收")
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--materials", default=None)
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

    data_dir = args.data_dir or tempfile.mkdtemp(prefix="r11_ws_")
    port = free_port()
    failures = []
    proc, client = start_server(data_dir, port)
    try:
        # S2 建 A、B 两批次
        _, payload = client.call("POST", "/api/v1/batches", {"topic": "双批次验收 A"})
        bid_a = (payload.get("data") or payload)["batch_id"]
        _, payload = client.call("POST", "/api/v1/batches", {"topic": "双批次验收 B"})
        bid_b = (payload.get("data") or payload)["batch_id"]
        REPORT["steps"]["s2_batches"] = {"A": bid_a, "B": bid_b, "pass": bid_a != bid_b}

        # S3 A 上传 2 篇真 PDF 至 readable
        sorted_names = sorted(files)
        for name in sorted_names[:2]:
            with open(files[name], "rb") as handle:
                data = handle.read()
            client.upload("/api/v1/batches/{}/papers".format(bid_a), name, data)
        papers_a = []
        for index in (1, 2):
            state = wait_paper(client, bid_a, "P%d" % index)
            assert state == "readable", "A 的 P%d 状态 %s" % (index, state)
            papers_a.append("P%d" % index)
        REPORT["steps"]["s3_upload"] = {"papers": papers_a, "pass": True}

        # S4 updated_at 隔离：A 入库后 A 变化且 B 不变
        _, payload = client.call("GET", "/api/v1/batches")
        items = {i["batch_id"]: i for i in (payload.get("data") or payload)["items"]}
        updated_a = items[bid_a]["updated_at"]
        updated_b = items[bid_b]["updated_at"]
        s4_ok = updated_a > items[bid_b]["created_at"] and updated_b == items[bid_b]["created_at"]
        REPORT["steps"]["s4_updated_at"] = {
            "A_updated": updated_a,
            "B_updated": updated_b,
            "pass": bool(s4_ok),
        }
        if not s4_ok:
            failures.append("S4")

        # S5 A 经 agent 入口提交速读（结构化意图）→ 轮询终态
        _, payload = client.call(
            "POST",
            "/api/v1/agent",
            {
                "batch_id": bid_a,
                "text": "",
                "action": "speed_read",
                "paper_ids": ["P1"],
                "trigger_source": "button",
            },
        )
        agent_data = payload.get("data") or payload
        task_id = agent_data.get("task_id")
        task = wait_task(client, task_id)
        s5_ok = bool(task) and task["status"] == "completed"
        REPORT["steps"]["s5_agent_speed_read"] = {
            "task_id": task_id,
            "status": task and task["status"],
            "trace_id": agent_data.get("trace_id"),
            "pass": s5_ok,
        }
        if not s5_ok:
            failures.append("S5")

        # S6 A 的卡片归属 A
        _, payload = client.call("GET", "/api/v1/batches/{}/papers/P1/card".format(bid_a))
        card = payload.get("data") or payload
        s6_ok = (card.get("header") or {}).get("paper_id") == "P1"
        REPORT["steps"]["s6_card_owner"] = {"paper_id": "P1", "pass": s6_ok}
        if not s6_ok:
            failures.append("S6")

        # S7 B 的卡片列表断言零变化（双批次隔离服务端侧）
        status, payload = client.call("GET", "/api/v1/batches/{}/papers/P1/card".format(bid_b))
        s7_ok = status == 404  # B 无该卡片（B 未上传论文）
        REPORT["steps"]["s7_b_isolation"] = {"http_status": status, "pass": bool(s7_ok)}
        if not s7_ok:
            failures.append("S7")

        # S8 trace 归属：trace 的 batch_id = A（V-R11-7）
        _, payload = client.call(
            "GET", "/api/v1/traces/{}".format(agent_data.get("trace_id"))
        )
        trace = payload.get("data") or payload
        s8_ok = trace.get("batch_id") == bid_a and (trace.get("skill") or {}).get("name") == "paper-reading"
        REPORT["steps"]["s8_trace_owner"] = {
            "trace_batch": trace.get("batch_id"),
            "skill": (trace.get("skill") or {}).get("name"),
            "pass": bool(s8_ok),
        }
        if not s8_ok:
            failures.append("S8")

        # S9 越界拒答（V-R11-12）
        _, payload = client.call(
            "POST",
            "/api/v1/agent",
            {
                "batch_id": bid_a,
                "text": "请生成一篇论文正文",
                "trigger_source": "natural_language",
            },
        )
        rej = payload.get("data") or payload
        _, trace_payload = client.call(
            "GET", "/api/v1/traces/{}".format(rej.get("trace_id"))
        )
        rej_trace = trace_payload.get("data") or trace_payload
        s9_ok = (
            rej.get("status") == "rejected"
            and rej_trace.get("status") == "rejected"
            and rej_trace.get("batch_id") == bid_a
        )
        REPORT["steps"]["s9_rejection"] = {
            "status": rej.get("status"),
            "trace_status": rej_trace.get("status"),
            "pass": bool(s9_ok),
        }
        if not s9_ok:
            failures.append("S9")

        # S10 A/B 各自 qa 提问（不同 scope）结果互不包含对方论文
        _, payload_a = client.call(
            "POST",
            "/api/v1/batches/{}/qa".format(bid_a),
            {"question": "P1 用了什么方法", "paper_ids": ["P1"], "mode": "auto"},
        )
        qa_a = payload_a.get("data") or payload_a
        status_b, payload_b = client.call(
            "POST",
            "/api/v1/batches/{}/qa".format(bid_b),
            {"question": "P1 用了什么方法", "paper_ids": ["P1"], "mode": "auto"},
        )
        qa_b = payload_b.get("data") or payload_b
        a_papers = {c.get("paper_id") for c in (qa_a.get("citations") or [])}
        # B 无可提问论文 → 409 E_PAPER_NOT_READY（既有口径），且不产出任何 groups
        s10_ok = bool(qa_a.get("groups")) and status_b in (200, 400, 404, 409) and not (qa_b.get("groups"))
        REPORT["steps"]["s10_qa_isolation"] = {
            "A_groups": len(qa_a.get("groups") or []),
            "B_status": status_b,
            "B_groups": len(qa_b.get("groups") or []),
            "A_citation_papers": sorted(a_papers),
            "pass": bool(s10_ok),
        }
        if not s10_ok:
            failures.append("S10")

        # S11 双路径同源：A 的 P2 分别经 agent 与直连生成 → 有效卡唯一（V-R11-8/UF-03）
        _, payload = client.call(
            "POST",
            "/api/v1/agent",
            {
                "batch_id": bid_a,
                "text": "",
                "action": "speed_read",
                "paper_ids": ["P2"],
                "trigger_source": "button",
            },
        )
        task_agent = wait_task(client, (payload.get("data") or payload)["task_id"])
        _, payload = client.call(
            "POST",
            "/api/v1/batches/{}/papers/P2/card".format(bid_a),
            {"mode": "auto"},
        )
        task_direct = wait_task(client, (payload.get("data") or payload)["task_id"])
        _, payload = client.call("GET", "/api/v1/batches/{}/papers/P2/card".format(bid_a))
        card2 = payload.get("data") or payload
        s11_ok = (
            task_agent["status"] == "completed"
            and task_direct["status"] == "completed"
            and (card2.get("header") or {}).get("paper_id") == "P2"
            and card2.get("status") != "invalidated"
        )
        REPORT["steps"]["s11_dual_path"] = {
            "agent_task": task_agent["status"],
            "direct_task": task_direct["status"],
            "card_status": card2.get("status"),
            "pass": bool(s11_ok),
        }
        if not s11_ok:
            failures.append("S11")
    finally:
        stop_server(proc)

    # S12 收尾：素材只读、报告落盘
    after_hashes = {n: sha256_file(p) for n, p in files.items()}
    materials_ok = before_hashes == after_hashes
    REPORT["steps"]["s12_materials_readonly"] = {"pass": materials_ok}
    if not materials_ok:
        failures.append("S12")

    required = [k for k, v in REPORT["steps"].items() if v.get("pass") is False]
    REPORT["result"] = "PASS" if not failures and not required else "FAIL"
    report_path = os.path.join(data_dir, "r11_workspace_report.json")
    try:
        with open(report_path, "w", encoding="utf-8") as handle:
            json.dump(REPORT, handle, ensure_ascii=False, indent=2)
    except OSError:
        report_path = "(报告写入失败)"
    print(json.dumps(REPORT, ensure_ascii=False, indent=2))
    print("report:", report_path)
    return 0 if REPORT["result"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())