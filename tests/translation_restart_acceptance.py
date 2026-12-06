"""r10 组3·3.2：翻译注册生命周期真重启验收（V-T1~V-T5）。

以子进程真正启停服务（terminate + wait 确认退出后启动新进程），
验证故障一修复：重启后读取已保存卡片/对比表并补译，不再返回
unknown_slot。素材只读（SHA-256 前后比对），数据落独立临时目录。

用法：
python -m tests.translation_restart_acceptance [--data-dir <目录>]
    [--materials <素材目录>] [--port <端口>] [--model-probe]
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

from core.translation.text import normalize_source, text_hash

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

    def call(self, method, path, body=None, timeout=60):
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
    # 复刻真实翻译环境：只读复制生产 service/model 配置到独立数据目录
    # （不修改生产配置；model.json 含凭证，不打印不进报告）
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
    log_path = os.path.join(data_dir, "restart_server.log")
    log_handle = open(log_path, "ab")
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
    assert proc.poll() is not None, "进程未真正停止"
    return proc.poll()


def wait_paper(client, bid, pid, timeout=300):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, payload = client.call("GET", "/api/v1/batches/{}/papers/{}".format(bid, pid))
        data = payload.get("data") or payload
        if data.get("status") in ("readable", "failed", "unsupported"):
            return data.get("status")
        time.sleep(0.4)
    return None


def wait_task_terminal(client, task_id, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, payload = client.call("GET", "/api/v1/tasks/{}".format(task_id))
        data = payload.get("data") or payload
        if data.get("status") in ("completed", "failed"):
            return data
        time.sleep(0.3)
    return None


def fill_items(client, bid, items):
    return client.call("POST", "/api/v1/translation/fill", {"batch_id": bid, "items": items})


def card_fill_item(card, section_index=0, item_index=0):
    """前端口径构造补译请求条目（slot_id + text_hash + source_text）。"""
    section = card["sections"][section_index]
    item = section["items"][item_index]
    source = str(item.get("text") or "")
    return {
        "slot_id": "card:{}:{}:{}".format(
            card["header"]["paper_id"], section["name"], item_index
        ),
        "text_hash": text_hash(normalize_source(source)),
        "source_text": source,
    }


def table_fill_item(table, dimension_index=0, column_index=0):
    dimension = table["dimensions"][dimension_index]
    paper_id = table["columns"][column_index]["paper_id"]
    cell = (table["cells"] or {}).get(dimension, {}).get(paper_id, {})
    source = str(cell.get("text") or "")
    return {
        "slot_id": "table:{}:{}:{}".format(table["table_id"], dimension, paper_id),
        "text_hash": text_hash(normalize_source(source)),
        "source_text": source,
    }


def error_sub(payload):
    detail = (payload.get("error") or {}).get("detail")
    if isinstance(detail, dict):
        return detail.get("sub")
    return None


def main():
    parser = argparse.ArgumentParser(description="翻译注册生命周期真重启验收")
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--materials", default=None)
    parser.add_argument("--port", type=int, default=None)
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

    data_dir = args.data_dir or tempfile.mkdtemp(prefix="r10_restart_")
    owns_tmp = args.data_dir is None
    port = args.port or free_port()
    failures = []

    # S1 生成：启动服务、五篇入库、P1/P3 卡片 + 双篇对比表
    proc, client = start_server(data_dir, port)
    try:
        status, payload = client.call("POST", "/api/v1/batches", {"topic": "真重启验收批次"})
        bid = (payload.get("data") or payload)["batch_id"]
        pids = []
        for name in sorted(files):
            with open(files[name], "rb") as handle:
                data = handle.read()
            status, payload = client.upload(
                "/api/v1/batches/{}/papers".format(bid), name, data
            )
            pid = (payload.get("data") or payload)["paper_id"]
            state = wait_paper(client, bid, pid)
            assert state == "readable", "论文 %s 状态 %s" % (pid, state)
            pids.append(pid)
        assert len(pids) == 5, pids
        REPORT["steps"]["s1_generate"] = {"batch_id": bid, "papers": pids, "pass": True}

        for pid in (pids[0], pids[2]):
            status, payload = client.call(
                "POST",
                "/api/v1/batches/{}/papers/{}/card".format(bid, pid),
                {"mode": "auto"},
            )
            assert status == 202, (status, payload)
            task = wait_task_terminal(client, (payload.get("data") or payload)["task_id"])
            assert task and task["status"] == "completed", task
        status, payload = client.call(
            "POST",
            "/api/v1/batches/{}/comparisons".format(bid),
            {"paper_ids": [pids[0], pids[2]]},
        )
        assert status == 202, (status, payload)
        task = wait_task_terminal(client, (payload.get("data") or payload)["task_id"])
        assert task and task["status"] == "completed", task
        table_a_id = task["result"]["table_id"]
        REPORT["steps"]["s1_generate"]["table_a_id"] = table_a_id
    finally:
        exit_code = stop_server(proc)
    REPORT["steps"]["s1_generate"]["server_exit"] = exit_code

    # S2 真重启：同目录同端口启动新进程
    proc, client = start_server(data_dir, port)
    try:
        bid = REPORT["steps"]["s1_generate"]["batch_id"]
        pids = REPORT["steps"]["s1_generate"]["papers"]

        # S3 V-T1：读取 P1 卡片（触发重建）→ 前端口径补译 → 不再 unknown_slot
        status, payload = client.call(
            "GET", "/api/v1/batches/{}/papers/{}/card".format(bid, pids[0])
        )
        assert status == 200, (status, payload)
        card_p1 = payload.get("data") or payload
        item = card_fill_item(card_p1)
        status, payload = fill_items(client, bid, [item])
        sub = error_sub(payload)
        s3_ok = status == 200 and sub is None and item["slot_id"] in (
            (payload.get("data") or payload).get("results") or {}
        )
        REPORT["steps"]["s3_vt1_card_fill"] = {
            "slot_id": item["slot_id"],
            "http_status": status,
            "error_sub": sub,
            "pass": bool(s3_ok),
        }
        if not s3_ok:
            failures.append("S3 V-T1")

        # S4 V-T2：伪造条目与错误哈希仍被拒绝
        forged = [{
            "slot_id": "card:{}:nonexistent:0".format(pids[0]),
            "text_hash": text_hash(normalize_source("anything")),
            "source_text": "anything",
        }]
        status, payload = fill_items(client, bid, forged)
        sub_forged = error_sub(payload)
        wrong_hash = dict(item, text_hash=text_hash(normalize_source("wrong")), source_text=item["source_text"] + " tampered")
        status2, payload2 = fill_items(client, bid, [wrong_hash])
        sub_hash = error_sub(payload2)
        s4_ok = sub_forged == "unknown_slot" and sub_hash == "hash_mismatch"
        REPORT["steps"]["s4_vt2_rejections"] = {
            "forged_sub": sub_forged,
            "hash_sub": sub_hash,
            "pass": bool(s4_ok),
        }
        if not s4_ok:
            failures.append("S4 V-T2")

        # S5 V-T3：P1卡→补译→P3卡→补译→回P1卡→补译（不串篇）
        card_p3 = client.call(
            "GET", "/api/v1/batches/{}/papers/{}/card".format(bid, pids[2])
        )[1]
        card_p3 = card_p3.get("data") or card_p3
        item_p1 = card_fill_item(card_p1)
        item_p3 = card_fill_item(card_p3)
        ok_p1 = fill_items(client, bid, [item_p1])
        ok_p3 = fill_items(client, bid, [item_p3])
        ok_p1_again = fill_items(client, bid, [item_p1])
        distinct = item_p1["slot_id"].split(":")[1] != item_p3["slot_id"].split(":")[1]
        s5_ok = (
            ok_p1[0] == 200 and ok_p3[0] == 200 and ok_p1_again[0] == 200
            and error_sub(ok_p1[1]) is None and error_sub(ok_p3[1]) is None
            and error_sub(ok_p1_again[1]) is None
            and distinct
        )
        REPORT["steps"]["s5_vt3_switch"] = {
            "p1_slot": item_p1["slot_id"],
            "p3_slot": item_p3["slot_id"],
            "all_ok": s5_ok,
            "pass": bool(s5_ok),
        }
        if not s5_ok:
            failures.append("S5 V-T3")

        # S6 V-T4：已保存对比表补译（含第二张表并存）
        table_a_id = REPORT["steps"]["s1_generate"]["table_a_id"]
        status, payload = client.call(
            "POST", "/api/v1/batches/{}/comparisons".format(bid),
            {"paper_ids": [pids[1], pids[3]]},
        )
        task_b = wait_task_terminal(client, (payload.get("data") or payload)["task_id"])
        assert task_b and task_b["status"] == "completed", task_b
        table_b_id = task_b["result"]["table_id"]
        status, payload = client.call(
            "GET", "/api/v1/batches/{}/comparisons/{}".format(bid, table_a_id)
        )
        assert status == 200, (status, payload)
        table_a = payload.get("data") or payload
        item_t = table_fill_item(table_a)
        status, payload = fill_items(client, bid, [item_t])
        sub_t = error_sub(payload)
        # 第二张表（并存互不覆盖）：读取后补译其单元格
        status_b, payload_b = client.call(
            "GET", "/api/v1/batches/{}/comparisons/{}".format(bid, table_b_id)
        )
        table_b = payload_b.get("data") or payload_b
        item_tb = table_fill_item(table_b)
        status_tb, payload_tb = fill_items(client, bid, [item_tb])
        sub_tb = error_sub(payload_tb)
        s6_ok = status == 200 and sub_t is None and status_tb == 200 and sub_tb is None
        REPORT["steps"]["s6_vt4_table_fill"] = {
            "table_a": table_a_id,
            "table_b": table_b_id,
            "slot_a": item_t["slot_id"],
            "slot_b": item_tb["slot_id"],
            "error_sub": sub_t,
            "error_sub_b": sub_tb,
            "pass": bool(s6_ok),
        }
        if not s6_ok:
            failures.append("S6 V-T4")

        # S7 V-T5：真实模型译文探测（不输出密钥）
        if args.model_probe:
            probe = client.call("GET", "/api/v1/settings/model")
            model_cfg = probe[1].get("data") or probe[1]
            enabled = bool(model_cfg.get("enabled"))
            if enabled:
                test = client.call("POST", "/api/v1/settings/model/test", {})
                test_data = test[1].get("data") or test[1]
                if (test_data or {}).get("ok"):
                    status, payload = fill_items(client, bid, [item_p1])
                    results = (payload.get("data") or payload).get("results") or {}
                    hit = results.get(item_p1["slot_id"]) or {}
                    real_ok = hit.get("status") == "ok" and hit.get("engine")
                    REPORT["steps"]["s7_vt5_real_translation"] = {
                        "status": hit.get("status"),
                        "engine": hit.get("engine"),
                        "chars": hit.get("chars"),
                        "pass": bool(real_ok),
                    }
                    if not real_ok:
                        failures.append("S7 V-T5")
                else:
                    REPORT["steps"]["s7_vt5_real_translation"] = {
                        "status": "未验证：模型连接测试失败",
                        "pass": None,
                    }
            else:
                REPORT["steps"]["s7_vt5_real_translation"] = {
                    "status": "未验证：模型未启用",
                    "pass": None,
                }
        else:
            REPORT["steps"]["s7_vt5_real_translation"] = {
                "status": "未验证：未启用 --model-probe",
                "pass": None,
            }
    finally:
        exit_code = stop_server(proc)
    REPORT["steps"]["s2_restart"] = {"server_exit": exit_code, "pass": exit_code is not None}

    # S8 素材只读 + 报告落盘
    after_hashes = {n: sha256_file(p) for n, p in files.items()}
    materials_ok = before_hashes == after_hashes
    REPORT["steps"]["s8_materials_readonly"] = {"pass": materials_ok}
    if not materials_ok:
        failures.append("S8")

    required = [k for k, v in REPORT["steps"].items() if v.get("pass") is False]
    REPORT["result"] = "PASS" if not failures and not required else "FAIL"
    report_path = os.path.join(data_dir, "restart_acceptance_report.json")
    try:
        with open(report_path, "w", encoding="utf-8") as handle:
            json.dump(REPORT, handle, ensure_ascii=False, indent=2)
    except OSError:
        report_path = "(报告写入失败)"
    print(json.dumps(REPORT, ensure_ascii=False, indent=2))
    print("report:", report_path)
    return 0 if REPORT["result"] == "PASS" else 1


def _first_table(client, bid):
    status, payload = client.call("GET", "/api/v1/batches/{}/tasks".format(bid))
    # 通过存储接口：读取全部对比（用 capability/diagnostics 不可靠）——
    # 简化：S6 已在生成第二张表时拿到 task 结果；这里用 card 列表接口不存在，
    # 因此由调用方传 table_id 更直接。此函数仅在 s6 中用于兜底：使用 tasks 接口。
    tasks_data = payload.get("data") or payload
    items = tasks_data.get("items") or []
    for task in items:
        if task.get("type") == "compare" and task.get("status") == "completed":
            result = task.get("result") or {}
            if result.get("table_id"):
                return result["table_id"]
    raise RuntimeError("未找到已完成的对比表")


if __name__ == "__main__":
    sys.exit(main())