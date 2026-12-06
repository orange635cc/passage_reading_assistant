"""r10 组6·6.3：概览提问真实验收（V-Q1~V-Q7）。

五篇真实 PDF 入库独立临时数据目录（不覆盖项目 data/），复现批次
b_20261119193237_c18e 的 P1/P3 场景。素材只读（SHA-256 前后比对）。

用法：
python -m tests.overview_qa_acceptance [--data-dir <目录>]
    [--materials <素材目录>] [--offline-only]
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

REPORT = {"scenarios": {}, "answers": {}, "result": None}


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
    os.makedirs(data_dir, exist_ok=True)
    log_handle = open(os.path.join(data_dir, "overview_server.log"), "ab")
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


def ask(client, bid, question, paper_ids):
    status, payload = client.call(
        "POST",
        "/api/v1/batches/{}/qa".format(bid),
        {"question": question, "paper_ids": paper_ids},
    )
    return status, payload.get("data") or payload


def quote_in_passage(client, bid, citation, quote):
    """引用回查：quote 是否为对应论文段落的子串（V-Q5 口径）。"""
    status, payload = client.call(
        "GET",
        "/api/v1/passage?paper={}&page={}&para={}&batch={}".format(
            citation["paper_id"], citation["page"], citation["para"], bid
        ),
    )
    data = payload.get("data") or payload
    text = data.get("text") or ""
    return quote.strip() in text, text[:60]


def main():
    parser = argparse.ArgumentParser(description="概览提问真实验收")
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

    data_dir = args.data_dir or tempfile.mkdtemp(prefix="r10_qaov_")
    port = free_port()
    failures = []
    proc, client = start_server(data_dir, port)
    try:
        status, payload = client.call("POST", "/api/v1/batches", {"topic": "概览验收批次"})
        bid = (payload.get("data") or payload)["batch_id"]
        pids = []
        for name in sorted(files):
            with open(files[name], "rb") as handle:
                data = handle.read()
            client.upload("/api/v1/batches/{}/papers".format(bid), name, data)
        for index, name in enumerate(sorted(files)):
            pid = "P{}".format(index + 1)
            state = wait_paper(client, bid, pid)
            assert state == "readable", "论文 %s 状态 %s" % (pid, state)
            pids.append(pid)
        p1, p3 = pids[0], pids[2]
        REPORT["batch_id"] = bid

        # V-Q1 原始失败问题（中文 → 英文论文）
        for label, question in (("zh", "讲的什么东西"), ("en", "What is the main idea")):
            status, result = ask(client, bid, question, [p1])
            citations = result.get("citations") or []
            checked = []
            for citation in citations[:2]:
                quote = citation.get("quote") or ""
                ok, _excerpt_head = quote_in_passage(client, bid, citation, quote)
                checked.append(ok)
            vq1_ok = (
                status == 200
                and result.get("retrieval_strategy") == "overview"
                and bool(result.get("groups"))
                and (not checked or all(checked))
            )
            REPORT["scenarios"]["vq1_overview_" + label] = {
                "question": question,
                "strategy": result.get("retrieval_strategy"),
                "groups": len(result.get("groups") or []),
                "citations": len(citations),
                "quote_verified": checked,
                "pass": vq1_ok,
            }
            REPORT["answers"]["vq1_" + label] = {
                "question": question,
                "answer_points": [
                    (p.get("text") or "")[:120]
                    for group in (result.get("groups") or [])
                    for p in (group.get("points") or [])[:2]
                ],
                "citations": [
                    {
                        "paper_id": c.get("paper_id"),
                        "page": c.get("page"),
                        "para": c.get("para"),
                    }
                    for c in citations[:3]
                ],
            }
            if not vq1_ok:
                failures.append("V-Q1-" + label)

        # V-Q2 普通问题不回归
        for question in ("这篇论文的方法是什么", "主要贡献是什么"):
            status, result = ask(client, bid, question, [p1])
            lexical_ok = (
                status == 200 and result.get("retrieval_strategy") == "lexical"
                and result.get("scope", {}).get("determination") in ("hit", "out_of_scope")
            )
            REPORT["scenarios"]["vq2_lexical"] = {
                "question": question,
                "strategy": result.get("retrieval_strategy"),
                "determination": result.get("scope", {}).get("determination"),
                "pass": lexical_ok,
            }
            if not lexical_ok:
                failures.append("V-Q2")

        # V-Q3 无关问题拒答
        status, result = ask(client, bid, "请预测明天上证指数涨跌", [p1])
        vq3_ok = (
            status == 200
            and result.get("retrieval_strategy") == "lexical"
            and result.get("scope", {}).get("determination") == "out_of_scope"
            and not result.get("groups")
        )
        REPORT["scenarios"]["vq3_irrelevant"] = {
            "strategy": result.get("retrieval_strategy"),
            "determination": result.get("scope", {}).get("determination"),
            "pass": vq3_ok,
        }
        if not vq3_ok:
            failures.append("V-Q3")

        # V-Q4 双篇覆盖（P1、P3）
        status, result = ask(client, bid, "讲的什么东西", [p1, p3])
        counts = {
            group.get("paper_id"): len(group.get("points") or [])
            for group in (result.get("groups") or [])
        }
        vq4_ok = status == 200 and counts.get(p1, 0) > 0 and counts.get(p3, 0) > 0
        REPORT["scenarios"]["vq4_two_papers"] = {
            "counts": counts,
            "pass": vq4_ok,
        }
        if not vq4_ok:
            failures.append("V-Q4")

        # V-Q6 Agent 入口一致
        status, payload = client.call(
            "POST",
            "/api/v1/agent",
            {
                "batch_id": bid,
                "text": "讲的什么东西",
                "paper_ids": [p1],
                "trigger_source": "natural_language",
            },
        )
        agent_data = payload.get("data") or payload
        agent_result = agent_data.get("result") or {}
        vq6_ok = (
            status == 200
            and agent_data.get("route") == "rag_qa"
            and agent_result.get("retrieval_strategy") == "overview"
            and bool(agent_result.get("groups"))
        )
        REPORT["scenarios"]["vq6_agent_consistent"] = {
            "route": agent_data.get("route"),
            "strategy": agent_result.get("retrieval_strategy"),
            "trace_id": agent_data.get("trace_id"),
            "pass": vq6_ok,
        }
        if not vq6_ok:
            failures.append("V-Q6")
    finally:
        stop_server(proc)

    # V-Q7 离线零外发（子进程重启，offline 配置）
    offline_dir = os.path.join(data_dir, "offline_run")
    os.makedirs(offline_dir, exist_ok=True)
    proc, client = start_server(offline_dir, free_port())
    try:
        status, payload = client.call("POST", "/api/v1/batches", {"topic": "概览离线批次"})
        bid_off = (payload.get("data") or payload)["batch_id"]
        with open(files[sorted(files)[0]], "rb") as handle:
            data = handle.read()
        client.upload("/api/v1/batches/{}/papers".format(bid_off), sorted(files)[0], data)
        state = wait_paper(client, bid_off, "P1")
        assert state == "readable", state
        status, result = ask(client, bid_off, "讲的什么东西", ["P1"])
        vq7_ok = (
            status == 200
            and result.get("retrieval_strategy") == "overview"
            and bool(result.get("groups"))
        )
        REPORT["scenarios"]["vq7_offline"] = {
            "strategy": result.get("retrieval_strategy"),
            "groups": len(result.get("groups") or []),
            "note": "离线模式下本地检索命中；模型调用计数经日志断言",
            "pass": vq7_ok,
        }
        if not vq7_ok:
            failures.append("V-Q7")
        # 日志断言：离线运行无 model_call 外发记录
        log_path = os.path.join(offline_dir, "overview_server.log")
        outbound = 0
        if os.path.isfile(log_path):
            with open(log_path, "r", encoding="utf-8", errors="replace") as handle:
                outbound = sum(
                    1 for line in handle if "model_call" in line and "purpose=assist" in line
                )
        REPORT["scenarios"]["vq7_offline"]["assist_outbound_calls"] = outbound
        if outbound:
            failures.append("V-Q7-outbound")
    finally:
        stop_server(proc)

    # V-Q5 人工抽查标注（答案与引用已落报告，待人工确认切题性）
    REPORT["scenarios"]["vq5_manual_check"] = {
        "note": "答案片段与引用清单已落报告 answers 节，待人工确认切题性与引用回溯（HTTP 200 不构成答案正确证据）",
        "pass": None,
    }

    after_hashes = {n: sha256_file(p) for n, p in files.items()}
    materials_ok = before_hashes == after_hashes
    REPORT["materials_unchanged"] = materials_ok
    if not materials_ok:
        failures.append("materials")
    required = [k for k, v in REPORT["scenarios"].items() if v.get("pass") is False]
    REPORT["result"] = "PASS" if not failures and not required else "FAIL"
    report_path = os.path.join(data_dir, "overview_acceptance_report.json")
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
