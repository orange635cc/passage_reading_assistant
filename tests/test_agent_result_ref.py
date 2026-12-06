"""r15 组2：结果引用纯函数与慢任务 trace 终态补全（AR-64/AR-72）。

纯函数直测 + 后台轮询同步替身，无 HTTP、无真实模型、不写真实 data/。
修复前：慢任务成功不写 result_ref，失败分支写入白名单外的 error 字段
会抛 ValueError 中断守护线程。
"""

import types
import unittest
from unittest import mock

from core.agent import result_ref
from app import agent_service


class ResultRefTests(unittest.TestCase):
    def test_for_card_keys_and_value(self):
        self.assertEqual(
            result_ref.for_card("c_abc"), {"type": "card", "card_id": "c_abc"}
        )

    def test_for_table_keys_and_value(self):
        self.assertEqual(
            result_ref.for_table("t_abc"), {"type": "table", "table_id": "t_abc"}
        )

    def test_empty_passthrough(self):
        self.assertEqual(
            result_ref.for_card(None), {"type": "card", "card_id": None}
        )
        self.assertEqual(
            result_ref.for_table(None), {"type": "table", "table_id": None}
        )


class CollectSkillResultTests(unittest.TestCase):
    def test_card_sets_consistent_ref(self):
        session = agent_service.AgentSession("b_test")
        with mock.patch.object(
            agent_service.card_service, "get_card", return_value={"card_id": "c_1"}
        ):
            result = session._collect_skill_result("paper-reading", ["P1"])
        self.assertEqual(result, {"card_id": "c_1"})
        self.assertEqual(session.result_id, "c_1")
        self.assertEqual(session.result_ref, {"type": "card", "card_id": "c_1"})

    def test_table_sets_consistent_ref(self):
        session = agent_service.AgentSession("b_test")
        tables = [
            {
                "table_id": "t_1",
                "status": "valid",
                "source_versions": {"P1": 1, "P2": 1},
                "generated_at": "2026-01-01T00:00:00",
            }
        ]
        with mock.patch.object(agent_service.repo, "list_tables", return_value=tables):
            result = session._collect_skill_result("paper-comparison", ["P1", "P2"])
        self.assertEqual(result["table_id"], "t_1")
        self.assertEqual(session.result_id, "t_1")
        self.assertEqual(session.result_ref, {"type": "table", "table_id": "t_1"})


class _SyncThread:
    """把后台线程替换为同步执行，避免测试中出现真实并发。"""

    def __init__(self, target=None, name=None, daemon=None):
        self._target = target

    def start(self):
        self._target()


class BackgroundPollTests(unittest.TestCase):
    def _run(self, task, collect, versions, result_ref_value=None,
             load_batch=None):
        session = agent_service.AgentSession("b_test")
        session.task_id = "k_1"
        session.result_id = "c_1"
        session.result_ref = result_ref_value or {"type": "card", "card_id": "c_1"}
        captured = {}

        def fake_update(trace_id, updates):
            captured["updates"] = dict(updates)
            return True

        threading_ns = types.SimpleNamespace(Thread=_SyncThread)
        with mock.patch.object(agent_service, "threading", threading_ns), \
                mock.patch.object(
                    agent_service.tasks, "get_task", return_value=task
                ), \
                mock.patch.object(
                    agent_service.trace_store, "update_trace", side_effect=fake_update
                ), \
                mock.patch.object(
                    session, "_collect_skill_result", return_value=collect
                ), \
                mock.patch.object(
                    session, "_load_batch", return_value=load_batch or {
                        "papers": [{"paper_id": "P1", "version": 1}]
                    }
                ), \
                mock.patch.object(session, "_check_skill_output"):
            session._spawn_background_poll("paper-reading", None, ["P1"], versions)
        return captured["updates"]

    def test_success_writes_result_ref(self):
        updates = self._run(
            {"status": "completed"}, {"header": {}}, {"P1": 1}
        )
        self.assertEqual(updates["status"], "success")
        self.assertEqual(updates["termination_reason"], "completed")
        self.assertEqual(
            updates["result_ref"], {"type": "card", "card_id": "c_1"}
        )

    def test_failed_has_reason_and_no_error_field(self):
        updates = self._run(
            {"status": "failed", "error": {"code": "E_TIMEOUT"}},
            None,
            {"P1": 1},
        )
        self.assertEqual(updates["status"], "failed")
        self.assertEqual(updates["termination_reason"], "task_timeout")
        self.assertNotIn("error", updates)
        self.assertNotIn("result_ref", updates)

    def test_version_invalid_has_reason_no_ref(self):
        updates = self._run(
            {"status": "completed"},
            {"header": {}},
            {"P1": 9},
            load_batch={"papers": [{"paper_id": "P1", "version": 1}]},
        )
        self.assertEqual(updates["termination_reason"], "version_invalid")
        self.assertNotIn("result_ref", updates)

    def test_switch_off_omits_result_ref(self):
        original = agent_service.AGENT_ASYNC_RESULT_REF_ENABLED
        try:
            agent_service.AGENT_ASYNC_RESULT_REF_ENABLED = False
            updates = self._run(
                {"status": "completed"}, {"header": {}}, {"P1": 1}
            )
            self.assertEqual(updates["status"], "success")
            self.assertNotIn("result_ref", updates)
        finally:
            agent_service.AGENT_ASYNC_RESULT_REF_ENABLED = original

    def test_default_switch_enabled(self):
        self.assertTrue(agent_service.AGENT_ASYNC_RESULT_REF_ENABLED)


if __name__ == "__main__":
    unittest.main()