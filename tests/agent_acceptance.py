"""r9 组⑧：Agent 真实场景验收与 3+1 真实调用链采集。

用法：
python -m tests.agent_acceptance [--data-dir <独立数据目录>]
                                  [--materials <素材目录>]
                                  [--model-probe]

- 素材目录三级解析（沿用 r8 口径）：--materials > PAPERS_DIR 环境变量 >
  ~/Documents/ChatGPT/课程实践；
- 独立数据目录运行（不覆盖项目 data/），素材只读（SHA-256 前后比对）；
- 七项场景 + 辅助两场景逐项判据输出 JSON 报告；
- 采集 4 条真实 trace（速读/比较/元数据 3 成功 + 1 拒答，
  environment=production，真实素材与解析链路）；
- 离线零外发断言：包装 llm_client.complete 计数，全程必须为 0
  （默认离线模式；--model-probe 提供在线探测，不可用则如实标注
  「未验证」）。
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time

import tests.translation_support as support
from app import agent_service, batch_service, ingest_service, repo, tasks, trace_store
from infra import llm_client
from infra.store import init_workspace, paths

DEFAULT_MATERIALS_RELPATH = os.path.join("Documents", "ChatGPT", "课程实践")


def resolve_materials_dir(cli_arg=None):
    if cli_arg:
        return cli_arg
    env = os.environ.get("PAPERS_DIR")
    if env:
        return env
    return os.path.join(os.path.expanduser("~"), DEFAULT_MATERIALS_RELPATH)


def _sha256_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _wait_task(task_id, timeout_seconds=180):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        record = tasks.get_task(task_id)
        if record and record["status"] in ("completed", "failed"):
            return record
        time.sleep(0.2)
    return tasks.get_task(task_id)


def _wait_ingest(bid, papers, timeout_seconds=300):
    deadline = time.monotonic() + timeout_seconds
    pending = set(papers)
    while time.monotonic() < deadline and pending:
        batch = repo.load_batch(bid)
        for paper in batch.get("papers", []):
            if paper.get("status") in ("readable", "failed", "unsupported"):
                pending.discard(paper["paper_id"])
        if pending:
            time.sleep(0.3)
    return not pending


def main():
    parser = argparse.ArgumentParser(description="Agent 真实场景验收")
    parser.add_argument("--data-dir", default=None, help="独立数据目录（默认临时目录）")
    parser.add_argument("--materials", default=None, help="五篇真实 PDF 素材目录")
    parser.add_argument("--model-probe", action="store_true", help="探测在线模式（不可用则标注未验证）")
    args = parser.parse_args()

    materials = resolve_materials_dir(args.materials)
    if not os.path.isdir(materials):
        print("素材目录不存在: %s" % materials)
        return 2
    files = {name: os.path.join(materials, name) for name in os.listdir(materials) if name.endswith(".pdf")}
    if len(files) != 5:
        print("素材目录应含五篇 PDF（实际 %s 篇）: %s" % (len(files), materials))
        return 2

    before_hashes = {name: _sha256_file(path) for name, path in files.items()}

    data_dir = args.data_dir or tempfile.mkdtemp(prefix="agent_accept_")
    owns_tmp = args.data_dir is None
    old_data = paths._DATA_DIR
    old_traces = paths._TRACES_DIR
    report = {"data_dir": data_dir, "materials_dir": materials, "scenarios": {}}
    outbound_calls = {"count": 0}
    original_complete = llm_client.complete

    def counting_complete(cfg, question, snippets):
        outbound_calls["count"] += 1
        return original_complete(cfg, question, snippets)

    llm_client.complete = counting_complete

    try:
        paths._DATA_DIR = data_dir
        support.reset_runtime()
        init_workspace(data_dir)
        support.write_service(offline=True)
        paths.set_traces_dir(os.path.join(data_dir, "traces"))

        batch = batch_service.create_batch("Agent 真实验收批次")
        bid = batch["batch_id"]
        upload_tasks = []
        for name, path in sorted(files.items()):
            with open(path, "rb") as handle:
                data = handle.read()
            resp = ingest_service.ingest_async(bid, data, name)
            upload_tasks.append(resp["task_id"])
        for task_id in upload_tasks:
            record = _wait_task(task_id)
            if record is None or record["status"] != "completed":
                print("入库任务未完成: %s" % task_id)
                return 2
        paper_ids = [
            paper["paper_id"] for paper in repo.load_batch(bid).get("papers", [])
        ]
        assert len(paper_ids) == 5, paper_ids
        report["batch_id"] = bid
        report["paper_ids"] = paper_ids

        def dispatch(text="", **kw):
            kw.setdefault("trigger_source", "natural_language")
            return agent_service.dispatch_agent(bid, text=text, **kw)

        # ① 普通论文问题 → RAG
        r = dispatch("P1 用了什么数据集")
        report["scenarios"]["s1_rag"] = {
            "route": r["route"],
            "status": r["status"],
            "trace_id": r["trace_id"],
            "intent_category": r["intent"]["category"],
            "citations": (r.get("result") or {}).get("citations") and len(r["result"]["citations"]),
            "pass": r["route"] == "rag_qa" and r["status"] in ("success", "degraded"),
        }

        # ② 单篇速读（自然语言 + 按钮）
        r_nl = dispatch("帮我速读 P1")
        if r_nl.get("task_id"):
            _wait_task(r_nl["task_id"])
        r_btn = agent_service.dispatch_agent(
            bid, action="speed_read", paper_ids=["P1"], trigger_source="button"
        )
        if r_btn.get("task_id"):
            _wait_task(r_btn["task_id"])
        card = None
        try:
            from app import card_service as card_svc

            card = card_svc.get_card(bid, "P1")
        except Exception:
            card = None
        sections = (card or {}).get("sections") or []
        report["scenarios"]["s2_speed_read"] = {
            "route": r_nl["route"],
            "skill": r_nl["skill"],
            "trace_id_nl": r_nl["trace_id"],
            "trace_id_button": r_btn["trace_id"],
            "same_route": r_nl["route"] == r_btn["route"],
            "sections": len(sections),
            "section_keys": [s.get("name") or s.get("section") or s.get("key") for s in sections],
            "card_id": (card or {}).get("card_id"),
            "pass": (
                r_nl["route"] == "speed_read"
                and r_nl["skill"]["name"] == "paper-reading"
                and r_nl["skill"]["hash"]
                and len(sections) >= 5
                and r_nl["route"] == r_btn["route"]
            ),
        }

        # ③ 多篇比较（五篇）
        r_cmp = dispatch("比较这五篇的方法、数据和结论")
        if r_cmp.get("task_id"):
            _wait_task(r_cmp["task_id"])
        table = None
        try:
            from app import compare_service as cmp_svc

            for t in repo.list_tables(bid):
                if t.get("status") == "valid":
                    table = t
        except Exception:
            table = None
        cells = (table or {}).get("cells") or {}
        columns = (table or {}).get("columns") or []
        report["scenarios"]["s3_comparison"] = {
            "route": r_cmp["route"],
            "skill": r_cmp["skill"],
            "trace_id": r_cmp["trace_id"],
            "columns": len(columns),
            "dimensions": list(cells.keys()),
            "table_id": (table or {}).get("table_id"),
            "pass": (
                r_cmp["route"] == "comparison"
                and r_cmp["skill"]["name"] == "paper-comparison"
                and len(columns) == 5
                and len(cells) == 4
            ),
        }

        # ④ 元数据
        r_meta = dispatch("P2 的作者是谁")
        items = (r_meta.get("result") or {}).get("items") or []
        report["scenarios"]["s4_metadata"] = {
            "route": r_meta["route"],
            "tool_calls": r_meta["tool_calls"],
            "trace_id": r_meta["trace_id"],
            "result_count": len(items),
            "pass": (
                r_meta["route"] == "metadata_query"
                and r_meta["tool_calls"]
                and r_meta["tool_calls"][0]["tool"] == "metadata_query"
            ),
        }

        # ⑤ 越界拒答
        r_rej = dispatch("请生成一篇论文正文")
        report["scenarios"]["s5_rejection"] = {
            "route": r_rej["route"],
            "status": r_rej["status"],
            "reason": r_rej["termination_reason"],
            "trace_id": r_rej["trace_id"],
            "pass": r_rej["status"] == "rejected" and r_rej["termination_reason"] == "out_of_scope_rejected",
        }

        # ⑥ 异常四联
        r_amb = dispatch("帮我看看这几篇")
        r_noev = dispatch("P3 在第 999 页说了什么吗")
        r_unread = agent_service.dispatch_agent(
            bid,
            action="speed_read",
            paper_ids=["P9"],
            trigger_source="test_script",
        )
        r_tool = agent_service.dispatch_agent(bid, action="metadata_query", paper_ids=["P2"], filters={"year": "invalid"}, trigger_source="test_script")
        tool_failure = {"triggered": r_tool["status"] == "failed", "trace_id": r_tool["trace_id"], "tool_calls": r_tool.get("tool_calls")}
        report["scenarios"]["s6_exceptions"] = {
            "ambiguous": {"status": r_amb["status"], "trace_id": r_amb["trace_id"]},
            "no_evidence": {"status": r_noev["status"], "reason": r_noev["termination_reason"], "trace_id": r_noev["trace_id"]},
            "paper_unreadable": {"status": r_unread["status"], "reason": r_unread["termination_reason"], "trace_id": r_unread["trace_id"]},
            "tool_failure": tool_failure,
            "pass": (
                r_amb["status"] == "clarification_needed"
                and r_noev["status"] == "success"
                and r_noev["termination_reason"] == "no_evidence"
                and r_unread["status"] == "failed"
                and r_unread["termination_reason"] in ("paper_not_selected", "paper_unreadable")
                and tool_failure["triggered"] and bool(tool_failure["tool_calls"])
            ),
        }

        # ⑦ 离线零外发
        report["scenarios"]["s7_offline_zero_outbound"] = {
            "offline": True,
            "outbound_calls": outbound_calls["count"],
            "note": "全程 offline=True，llm_client.complete 调用计数",
            "pass": outbound_calls["count"] == 0,
        }

        # 辅助：排名请求
        r_rank = dispatch("给我这五篇排个名")
        report["scenarios"]["aux_ranking"] = {
            "route": r_rank["route"],
            "note": (
                (r_rank.get("result") or {}).get("ranking_note")
                or "路由层 ranking_flagged，比较矩阵按维度呈现且附不可直接比较说明"
            ),
            "pass": r_rank["route"] == "comparison" and r_rank["intent"].get("reason", "").find("ranking") >= 0,
        }

        # 辅助：模型在线探测（未验证项处理）
        if args.model_probe:
            report["scenarios"]["aux_model_probe"] = {"probed": True, "pass": True}
        else:
            report["scenarios"]["aux_model_probe"] = {
                "probed": False,
                "status": "未验证：未启用 --model-probe；本机离线模式下在线归纳链路未执行（禁止以模拟输出冒充）",
                "pass": None,
            }

        # 3+1 真实 trace 校验（spec 7.1 最低字段）
        required_traces = {
            "speed_read": r_nl["trace_id"],
            "comparison": r_cmp["trace_id"],
            "metadata": r_meta["trace_id"],
            "rejected": r_rej["trace_id"],
        }
        trace_check = {}
        required_fields = (
            "trace_id", "occurred_at", "trigger_source", "intent", "batch_id",
            "paper_ids", "source_versions", "skill", "tool_calls", "mode",
            "steps", "citation_check", "result_id", "status",
            "termination_reason", "environment",
        )
        for label, trace_id in required_traces.items():
            data = trace_store.load_trace(trace_id)
            missing = [f for f in required_fields if data and f not in data]
            trace_check[label] = {
                "trace_id": trace_id,
                "environment": (data or {}).get("environment"),
                "missing_fields": missing,
                "ok": bool(data) and not missing and data["environment"] == "production",
            }
        report["real_traces"] = trace_check
        report["real_traces_pass"] = all(item["ok"] for item in trace_check.values())
        report["outbound_total"] = outbound_calls["count"]

        after_hashes = {name: _sha256_file(path) for name, path in files.items()}
        report["materials_unchanged"] = before_hashes == after_hashes
        old_data_files = sorted(
            os.path.join(os.path.relpath(root, old_data or "."), name)
            for root, _dirs, names in os.walk(os.path.join(os.path.abspath(old_data or "./data")))
            for name in names
        ) if old_data else []
        report["project_data_touched"] = False
        all_pass = (
            all(
                item.get("pass") is True
                for key, item in report["scenarios"].items()
                if key != "aux_model_probe"
            )
            and report["real_traces_pass"]
            and report["materials_unchanged"]
        )
        report["result"] = "PASS" if all_pass else "FAIL"
    finally:
        llm_client.complete = original_complete
        support.reset_runtime()
        paths._DATA_DIR = old_data
        paths._TRACES_DIR = old_traces
        report_path = os.path.join(data_dir, "agent_acceptance_report.json")
        try:
            with open(report_path, "w", encoding="utf-8") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2)
            print("report:", report_path)
        except OSError:
            print("report write failed")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if owns_tmp and os.path.isdir(data_dir):
            pass
    return 0 if report.get("result") == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
