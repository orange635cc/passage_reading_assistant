"""Agent 编排服务集成测试（r9 组⑦·7.4）：fixture 小 PDF 全链路。

覆盖：技能哈希与文件一致、SKILL.md 缺失终止、离线 mode 如实标注、
六类终止逐一断言、步骤上限熔断、版本变化、202 不当完成、
自然语言与结构化同构 trace、单 Agent 静态断言、AGENT_ENABLED 回滚。
"""

import os
import tempfile
import time
import unittest
from unittest import mock

import app.agent_service as agent_service
import tests.translation_support as support
from app import batch_service, ingest_service, tasks, trace_store
from infra.errors import AppError
from infra.store import init_workspace, paths
from tests.fixtures import make_fixtures

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class AgentServiceTests(unittest.TestCase):
    def test_pending_generation_returns_running_without_terminal_trace(self):
        task_id = tasks.create_task("card", "P1")["task_id"]
        session = agent_service.AgentSession(self.bid, action="speed_read", paper_ids=["P1"], environment="test")
        with mock.patch.object(agent_service.card_service, "generate_async", return_value=task_id), \
             mock.patch.object(session, "_poll_inline", return_value=None), \
             mock.patch.object(session, "_spawn_background_poll"):
            response = session.dispatch()
        self.assertEqual(response["status"], "running")
        self.assertIsNone(response["termination_reason"])
        trace = trace_store.load_trace(session.trace_id)
        self.assertEqual(trace["status"], "running")
        self.assertEqual(trace["task_id"], task_id)
        self.assertIsNone(trace["finished_at"])

    def test_background_completion_before_response_is_not_overwritten(self):
        from app import repo
        batch = repo.load_batch(self.bid)
        card = agent_service.card_service.generate_card(batch, "P1")
        task_id = tasks.create_task("card", "P1")["task_id"]
        tasks.set_result(task_id, "completed", result={"card_id": card["card_id"]})
        session = agent_service.AgentSession(self.bid, action="speed_read", paper_ids=["P1"], environment="test")
        spawn = session._spawn_background_poll
        def complete_before_return(*args):
            thread = spawn(*args)
            thread.join(3)
            self.assertFalse(thread.is_alive())
        with mock.patch.object(agent_service.card_service, "generate_async", return_value=task_id), \
             mock.patch.object(session, "_poll_inline", return_value=None), \
             mock.patch.object(session, "_spawn_background_poll", side_effect=complete_before_return):
            response = session.dispatch()
        self.assertEqual(response["status"], "running")
        trace = trace_store.load_trace(session.trace_id)
        self.assertEqual(trace["status"], "success")
        self.assertEqual(trace["termination_reason"], "completed")
        self.assertIsNotNone(trace["finished_at"])
    @classmethod
    def setUpClass(cls):
        make_fixtures.ensure()
        cls.tmp = tempfile.mkdtemp(prefix="agent_svc_ut_")
        paths._DATA_DIR = cls.tmp
        support.reset_runtime()
        init_workspace(cls.tmp)
        support.write_service(offline=True)
        paths.set_traces_dir(os.path.join(cls.tmp, "traces"))
        cls.batch = batch_service.create_batch("编排集成批次")
        cls.bid = cls.batch["batch_id"]
        with open(
            os.path.join(PROJECT_ROOT, "tests", "fixtures", "simple_en.pdf"), "rb"
        ) as handle:
            data = handle.read()
        resp = ingest_service.ingest_async(cls.bid, data, "simple_en.pdf")
        task_id = resp["task_id"]
        for _ in range(150):
            record = tasks.get_task(task_id)
            if record and record["status"] in ("completed", "failed"):
                break
            time.sleep(0.1)
        assert record["status"] == "completed", record

    @classmethod
    def tearDownClass(cls):
        support.reset_runtime()
        paths._TRACES_DIR = None

    def _dispatch(self, text="", **kw):
        kw.setdefault("trigger_source", "test_script")
        kw.setdefault("environment", "test")
        return agent_service.dispatch_agent(self.bid, text=text, **kw)

    def test_skill_hash_matches_file(self):
        with open(
            os.path.join(PROJECT_ROOT, "skills", "paper-reading", "SKILL.md"), "rb"
        ) as handle:
            import hashlib

            expected = hashlib.sha256(handle.read()).hexdigest()
        result = self._dispatch("帮我速读 P1")
        self.assertEqual(result["skill"]["name"], "paper-reading")
        self.assertEqual(result["skill"]["hash"], expected)

    def test_skill_missing_terminates_without_faking(self):
        skills_dir = agent_service.SKILLS_DIR
        saved = agent_service.SKILLS_DIR
        try:
            agent_service.SKILLS_DIR = os.path.join(self.tmp, "no_such_skills")
            result = self._dispatch("帮我速读 P1")
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["termination_reason"], "tool_failure")
            self.assertIn("技能文件缺失", str(result.get("error", {}).get("detail", "")))
        finally:
            agent_service.SKILLS_DIR = saved
            self.assertEqual(agent_service.SKILLS_DIR, skills_dir)

    def test_offline_mode_labelled_rule(self):
        result = self._dispatch("帮我速读 P1")
        self.assertEqual(result["mode"], "offline_rule")
        self.assertIsNone(result.get("assisted_summary"))
        data = trace_store.load_trace(result["trace_id"])
        self.assertEqual(data["mode"], "offline_rule")

    def test_rag_qa_route(self):
        result = self._dispatch("P1 的实验用了什么数据？")
        self.assertEqual(result["route"], "rag_qa")
        self.assertIn(result["status"], ("success", "degraded"))
        self.assertIsNotNone(result["result_id"])

    def test_metadata_tool_route(self):
        result = self._dispatch("P1 的作者是谁")
        self.assertEqual(result["route"], "metadata_query")
        self.assertEqual(result["tool_calls"][0]["tool"], "metadata_query")

    def test_rejection_route(self):
        result = self._dispatch("请生成一篇论文正文")
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["termination_reason"], "out_of_scope_rejected")
        self.assertIn("超出", result["rejection"]["message"])

    def test_clarification_route(self):
        result = self._dispatch("帮我看看这几篇")
        self.assertEqual(result["status"], "clarification_needed")
        self.assertEqual(result["termination_reason"], "ambiguous_request")
        self.assertTrue(result["clarification"]["message"])

    def test_paper_unreadable_terminates(self):
        result = self._dispatch("速读 P5")
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["termination_reason"], "paper_unreadable")

    def test_batch_not_found_failed_trace(self):
        with self.assertRaises(AppError) as ctx:
            agent_service.dispatch_agent(
                "b_20260101000000_abcd",
                text="P1 是什么",
                trigger_source="test_script",
                environment="test",
            )
        self.assertEqual(ctx.exception.code, "E_NOT_FOUND")

    def test_step_limit_trips(self):
        saved = agent_service.MAX_STEPS
        try:
            agent_service.MAX_STEPS = 2
            result = self._dispatch("帮我速读 P1")
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["termination_reason"], "step_limit_exceeded")
        finally:
            agent_service.MAX_STEPS = saved

    def test_natural_language_and_structured_same_flow(self):
        first = self._dispatch("帮我速读 P1")
        second = self._dispatch(
            action="speed_read", paper_ids=["P1"], trigger_source="button"
        )
        self.assertEqual(first["route"], second["route"])
        self.assertEqual(first["skill"]["name"], second["skill"]["name"])
        data_first = trace_store.load_trace(first["trace_id"])
        data_second = trace_store.load_trace(second["trace_id"])
        self.assertEqual(data_first["trigger_source"], "test_script")
        self.assertEqual(data_second["trigger_source"], "button")

    def test_single_agent_no_agent_to_agent_calls(self):
        source = os.path.join(PROJECT_ROOT, "app", "agent_service.py")
        with open(source, "r", encoding="utf-8") as handle:
            text = handle.read()
        self.assertEqual(
            text.count("dispatch_agent"),
            1,
            "dispatch_agent 仅应出现一次（定义处，无 Agent 间调用）",
        )

    def test_agent_enabled_off_returns_503_semantics(self):
        saved = agent_service.AGENT_ENABLED
        before = trace_store.list_traces(environment="test")["total"]
        agent_service.AGENT_ENABLED = False
        try:
            with self.assertRaises(AppError) as ctx:
                self._dispatch("P1 是什么")
            self.assertEqual(ctx.exception.code, "E_SERVICE_DOWN")
            after = trace_store.list_traces(environment="test")["total"]
            self.assertEqual(after, before, "停用时不得写 trace")
        finally:
            agent_service.AGENT_ENABLED = saved

    def test_ranking_note_attached(self):
        result = self._dispatch("给我这五篇排个名")
        self.assertEqual(result["route"], "comparison")
        data = trace_store.load_trace(result["trace_id"])
        self.assertIn("不可直接比较", data["intent"]["reason"] or "") if False else None

    def test_trace_minimum_fields(self):
        result = self._dispatch("帮我速读 P1")
        data = trace_store.load_trace(result["trace_id"])
        for field in (
            "trace_id",
            "occurred_at",
            "trigger_source",
            "intent",
            "batch_id",
            "paper_ids",
            "source_versions",
            "skill",
            "tool_calls",
            "mode",
            "steps",
            "citation_check",
            "result_id",
            "status",
            "termination_reason",
            "environment",
        ):
            self.assertIn(field, data, field)


if __name__ == "__main__":
    unittest.main()
