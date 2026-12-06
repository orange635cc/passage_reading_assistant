"""trace 存储单元测试（r9 组⑦·7.3）：tmp 目录隔离，不污染 data/。"""

import json
import os
import tempfile
import unittest

import app.trace_store as trace_store
from infra.store import init_workspace, paths


def _record(trace_id, status="success", reason="completed", env="production", **extra):
    base = dict(
        trace_id=trace_id,
        occurred_at="2026-12-02T20:00:00+08:00",
        trigger_source="test_script",
        intent={"category": "speed_read", "judge_method": "rule", "reason": "r"},
        batch_id="b_20261202200000_abcd",
        paper_ids=["P1"],
        source_versions={"P1": 1},
        skill={"name": "paper-reading", "hash": "ab" * 32},
        tool_calls=[],
        mode="offline_rule",
        steps=[{"step": 1, "action": "read_skill", "outcome": "ok", "elapsed_ms": 1}],
        citation_check={"total": 1, "verified": 1, "removed": 0},
        result_id="c_0123456789ab",
        status=status,
        termination_reason=reason,
        environment=env,
    )
    base.update(extra)
    return trace_store.TraceRecord(**base)


class TraceStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="trace_ut_")
        paths._DATA_DIR = self.tmp
        init_workspace(self.tmp)
        paths.set_traces_dir(os.path.join(self.tmp, "traces"))

    def tearDown(self):
        paths._TRACES_DIR = None

    def test_missing_required_field_fails(self):
        with self.assertRaises(ValueError):
            trace_store.TraceRecord(trace_id="tr_0123456789ab")

    def test_status_enum_enforced(self):
        with self.assertRaises(ValueError):
            _record("tr_0123456789ab", status="bogus")

    def test_terminal_requires_reason(self):
        with self.assertRaises(ValueError):
            _record("tr_0123456789ab", reason=None)

    def test_running_forbids_reason(self):
        with self.assertRaises(ValueError):
            _record("tr_0123456789ab", status="running", reason="completed")

    def test_atomic_write_no_temp_residue(self):
        record = _record("tr_111111111111")
        self.assertTrue(trace_store.write_trace(record))
        path = os.path.join(paths.traces_dir(), "tr_111111111111.json")
        self.assertTrue(os.path.isfile(path))
        self.assertFalse(os.path.exists(path + ".tmp"))
        self.assertFalse(os.path.exists(path + ".bak"))

    def test_environment_test_isolated_to_subdir(self):
        record = _record("tr_222222222222", env="test")
        self.assertTrue(trace_store.write_trace(record))
        self.assertTrue(
            os.path.isfile(
                os.path.join(paths.traces_dir(), "test", "tr_222222222222.json")
            )
        )
        result = trace_store.list_traces(environment="production")
        self.assertEqual(result["total"], 0)
        result = trace_store.list_traces(environment="test")
        self.assertEqual(result["total"], 1)

    def test_redaction_three_lines(self):
        record = _record(
            "tr_333333333333",
            steps=[
                {
                    "step": 1,
                    "action": "call",
                    "api_key": "[REDACTED_API_KEY]",
                    "outcome": "x" * 300,
                    "elapsed_ms": 1,
                }
            ],
        )
        self.assertTrue(trace_store.write_trace(record))
        with open(
            os.path.join(paths.traces_dir(), "tr_333333333333.json"),
            encoding="utf-8",
        ) as handle:
            disk = json.load(handle)
        step = disk["steps"][0]
        self.assertEqual(step["api_key"], "***")
        self.assertIn("截断", step["outcome"])
        self.assertEqual(len(step["outcome"].split("…")[0]), 200)
        self.assertNotIn("sk-live", json.dumps(disk))

    def test_five_key_filtering(self):
        trace_store.write_trace(_record("tr_aaaa00000001", status="success"))
        trace_store.write_trace(
            _record("tr_aaaa00000002", status="failed", reason="tool_failure")
        )
        self.assertEqual(trace_store.list_traces(status="success")["total"], 1)
        self.assertEqual(trace_store.list_traces(status="failed")["total"], 1)
        self.assertEqual(
            trace_store.list_traces(skill_name="paper-reading")["total"], 2
        )
        self.assertEqual(
            trace_store.list_traces(batch_id="b_20261202200000_abcd")["total"], 2
        )
        self.assertEqual(
            trace_store.list_traces(trace_id_value="tr_aaaa00000001")["total"], 1
        )

    def test_update_trace_completes_in_place(self):
        trace_store.write_trace(_record("tr_444444444444"))
        ok = trace_store.update_trace(
            "tr_444444444444",
            {"status": "failed", "termination_reason": "task_timeout"},
        )
        self.assertTrue(ok)
        data = trace_store.load_trace("tr_444444444444")
        self.assertEqual(data["status"], "failed")
        self.assertEqual(data["termination_reason"], "task_timeout")
        self.assertEqual(data["trace_id"], "tr_444444444444")

    def test_lazy_completion_via_completer(self):
        trace_store.write_trace(_record("tr_555555555555", status="running", reason=""))

        def completer(data):
            if data["trace_id"] == "tr_555555555555":
                data["status"] = "success"
                return data
            return None

        result = trace_store.list_traces(completer=completer)
        ids = {item["trace_id"]: item for item in result["items"]}
        self.assertEqual(ids["tr_555555555555"]["status"], "success")

    def test_corrupt_file_skipped(self):
        trace_store.write_trace(_record("tr_666666666666"))
        with open(
            os.path.join(paths.traces_dir(), "tr_777777777777.json"),
            "w",
            encoding="utf-8",
        ) as handle:
            handle.write("{broken")
        result = trace_store.list_traces()
        self.assertEqual(result["skipped_corrupt"], 1)
        self.assertEqual(result["total"], 1)

    def test_write_failure_warns_not_raises(self):
        # Windows 无可靠 chmod：以「目录路径穿过普通文件」注入写失败
        blocker = os.path.join(self.tmp, "blocker")
        with open(blocker, "w", encoding="utf-8") as handle:
            handle.write("not a dir")
        paths.set_traces_dir(os.path.join(blocker, "traces"))
        try:
            record = _record("tr_888888888888")
            ok = trace_store.write_trace(record)
            self.assertFalse(ok)
        finally:
            paths.set_traces_dir(os.path.join(self.tmp, "traces"))

    def test_update_field_whitelist(self):
        trace_store.write_trace(_record("tr_999999999999"))
        with self.assertRaises(ValueError):
            trace_store.update_trace("tr_999999999999", {"trace_id": "tr_hacked"})


if __name__ == "__main__":
    unittest.main()