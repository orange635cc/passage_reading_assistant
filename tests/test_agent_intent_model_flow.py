"""r12 编排两级链 mock 集成测试（tasks 4.2，VR-01 七场景 + 补充用例）。

fixture：复用 test_agent_service.py 模式（小 PDF + 独立 tmp + traces）；
在线态构造 write_service(offline=False) + write_model(last_test_ok=True)；
setUp/tearDown 强制离线复位防在线态泄漏。mock complete 为计数器包装。
模型路径用例显式 monkeypatch INTENT_MODEL_ENABLED=True。
"""

import os
import tempfile
import time
import unittest
from unittest import mock

import app.agent_service as agent_service
import tests.translation_support as support
from app import batch_service, ingest_service, tasks, trace_store
from infra import llm_client
from infra.errors import AppError
from infra.store import init_workspace, paths
from tests.fixtures import make_fixtures

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

INTENT_MARK = "意图判断器"


def _wait_task(task_id, timeout_seconds=120):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        record = tasks.get_task(task_id)
        if record and record["status"] in ("completed", "failed"):
            return record
        time.sleep(0.1)
    return tasks.get_task(task_id)


def model_json(category, paper_ids=None, candidates=None, reason="t"):
    import json

    return json.dumps(
        {
            "category": category,
            "paper_ids": paper_ids or [],
            "candidates": candidates or [],
            "reason": reason,
        },
        ensure_ascii=False,
    )


class IntentModelFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        make_fixtures.ensure()
        cls.tmp = tempfile.mkdtemp(prefix="r12_flow_")
        paths._DATA_DIR = cls.tmp
        support.reset_runtime()
        init_workspace(cls.tmp)
        paths.set_traces_dir(os.path.join(cls.tmp, "traces"))
        cls.batch = batch_service.create_batch("r12 意图链批次")
        cls.bid = cls.batch["batch_id"]
        for fixture in ("simple_en.pdf", "two_columns.pdf"):
            with open(os.path.join(PROJECT_ROOT, "tests", "fixtures", fixture), "rb") as handle:
                data = handle.read()
            resp = ingest_service.ingest_async(cls.bid, data, fixture)
            record = _wait_task(resp["task_id"])
            assert record["status"] == "completed", record

    @classmethod
    def tearDownClass(cls):
        support.write_service(offline=True)
        support.reset_runtime()
        paths._TRACES_DIR = None

    def setUp(self):
        # 每用例默认离线复位（防在线态泄漏污染既有用例）
        support.write_service(offline=True)
        self._calls = {"n": 0}

    def tearDown(self):
        support.write_service(offline=True)

    def _online(self):
        support.write_service(offline=False)
        support.write_model(address="http://test", last_test_ok=True)

    def _complete_wrapper(self, behavior):
        """计数器包装：意图调用走 behavior；其余（技能归纳等既有链路）
        以受控异常模拟模型失败（避免测试对不存在地址发起真实连接，
        归纳降级为 r9 既有行为不影响意图链断言）。"""
        session = self

        def wrapper(cfg, question, snippets):
            if INTENT_MARK in str(question):
                session._calls["n"] += 1
                return behavior(cfg, question, snippets)
            raise AppError("E_MODEL_UNAVAILABLE", "归纳链测试替身（非意图调用）")

        return wrapper

    def _trace(self, trace_id):
        return trace_store.load_trace(trace_id) or {}

    def _dispatch(self, text="", **kw):
        kw.setdefault("trigger_source", "test_script")
        kw.setdefault("environment", "test")
        return agent_service.dispatch_agent(self.bid, text=text, **kw)

    def _steps_of(self, trace_id):
        data = trace_store.load_trace(trace_id)
        return [
            s for s in (data or {}).get("steps", []) if s.get("action") == "intent_model"
        ]

    # --- VR-01 七场景主表 ---

    def test_s1_valid_json_routes_via_model(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(lambda *a: model_json("comparison", ["P1", "P2"])),
        ):
            result = self._dispatch("整理P1，P2两篇论文的差别")
        self.assertEqual(result["route"], "comparison")
        self.assertEqual(result["intent"]["judge_method"], "model")
        self.assertEqual(self._calls["n"], 1)
        trace = self._trace(result["trace_id"])
        self.assertEqual(set(trace.get("paper_ids") or []), {"P1", "P2"})
        steps = [s for s in trace.get("steps", []) if s.get("action") == "intent_model"]
        self.assertTrue(steps and "ok" in steps[-1]["outcome"])

    def test_s2_model_error_fallback_rule(self):
        self._online()

        def boom(cfg, question, snippets):
            raise AppError("E_MODEL_UNAVAILABLE", "模型不可用")

        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client, "complete", side_effect=self._complete_wrapper(boom)
        ):
            result = self._dispatch("P1 用了什么数据集")
        self.assertEqual(result["route"], "rag_qa")
        self.assertEqual(result["intent"]["judge_method"], "rule")
        self.assertEqual(self._calls["n"], 1)
        steps = self._steps_of(result["trace_id"])
        self.assertTrue(any("error" in s["outcome"] for s in steps))

    def test_s3_model_timeout_fallback(self):
        self._online()

        def hang(cfg, question, snippets):
            raise AppError("E_MODEL_UNAVAILABLE", "request timed out")

        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client, "complete", side_effect=self._complete_wrapper(hang)
        ):
            result = self._dispatch("P1 用了什么数据集")
        self.assertEqual(result["route"], "rag_qa")
        self.assertEqual(result["intent"]["judge_method"], "rule")
        steps = self._steps_of(result["trace_id"])
        self.assertTrue(any("timeout" in s["outcome"] for s in steps))

    def test_s4_invalid_output_fallback(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(lambda *a: model_json("rag_qa")),
        ):
            result = self._dispatch("P1 用了什么数据集")
        self.assertEqual(result["intent"]["judge_method"], "rule")
        steps = self._steps_of(result["trace_id"])
        self.assertTrue(any("invalid" in s["outcome"] for s in steps))

    def test_s5_model_out_of_scope_second_line(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(lambda *a: model_json("out_of_scope")),
        ):
            result = self._dispatch("帮我把这两篇的要点合并成一篇新文章")
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["intent"]["judge_method"], "model")
        self.assertEqual(result["intent"]["category"], "out_of_scope")

    def test_s6_wordlist_hit_no_model_call(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(lambda *a: model_json("rag_qa")),
        ):
            result = self._dispatch("把 P1 全文翻译成中文")
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["intent"]["judge_method"], "rule")
        self.assertEqual(self._calls["n"], 0)

    def test_s7_offline_zero_model_calls(self):
        # 离线 fixture（setUp 默认）：意图判断零模型调用
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(lambda *a: model_json("comparison", ["P1", "P2"])),
        ):
            result = self._dispatch("整理P1，P2两篇论文的差别")
        self.assertEqual(result["intent"]["judge_method"], "rule")
        self.assertEqual(self._calls["n"], 0)
        self.assertEqual(result["route"], "comparison")
        steps = self._steps_of(result["trace_id"])
        self.assertEqual(steps, [])

    # --- 补充用例（8~16）---

    def test_s8_user_phrase_five_papers(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(
                lambda *a: model_json("comparison", ["P1", "P2"])
            ),
        ):
            result = self._dispatch("简要整理这5篇论文的异同", paper_ids=None)
        # 批次仅 2 篇可读：R1 显式 {P1..P5} 与模型 {P1,P2} 不等 → invalid 降级规则
        # 规则链「这5篇」→ 5 篇引用但可读仅 2 篇 → comparison 澄清或路由
        self.assertIn(result["route"], ("comparison", "clarification"))
        self.assertEqual(self._calls["n"], 1)

    def test_s9_deictic_binds_panel_selection(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(lambda *a: model_json("comparison", ["P1", "P2"])),
        ):
            result = self._dispatch("这两篇讲的重点有什么不一样", paper_ids=["P1", "P2"])
        self.assertEqual(result["route"], "comparison")
        self.assertEqual(result["intent"]["judge_method"], "model")
        trace = self._trace(result["trace_id"])
        self.assertEqual(set(trace.get("paper_ids") or []), {"P1", "P2"})

    def test_s10_no_signal_no_guess(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            # 模型给出真子集 {P1}（批次可读 {P1,P2}）：R4 无信号不猜 → 转澄清
            side_effect=self._complete_wrapper(lambda *a: model_json("comparison", ["P1"])),
        ):
            result = self._dispatch("那两篇怎么样")
        self.assertEqual(result["status"], "clarification_needed")
        self.assertEqual(result["intent"]["judge_method"], "model")

    def test_s11_postcheck_comparison_needs_two(self):
        self._online()
        # text 显式 {P1} 与模型一致 → R1 采纳 → 回喂后置校验触发单篇澄清
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(lambda *a: model_json("comparison", ["P1"])),
        ):
            result = self._dispatch("比较P1和它旁边那篇的要点")
        self.assertEqual(result["status"], "clarification_needed")
        self.assertIn("比较至少需要两篇", result["clarification"]["message"])
        self.assertEqual(result["intent"]["judge_method"], "model")

    def test_s12_ranking_not_generated(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(lambda *a: model_json("comparison", ["P1", "P2"])),
        ):
            result = self._dispatch("给我排个名")
        self.assertEqual(result["route"], "comparison")
        self.assertEqual(result["intent"]["judge_method"], "model")
        # ranking 标注行为：trace 的 intent reason 含 ranking（不生成排名结论）
        trace = self._trace(result["trace_id"])
        self.assertIn("ranking", trace.get("intent", {}).get("reason", ""))

    def test_s13_multi_task_precheck_skips_model(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(lambda *a: model_json("rag_qa")),
        ):
            result = self._dispatch("先速读P1再比较P2 P3")
        self.assertEqual(self._calls["n"], 0)
        self.assertEqual(result["status"], "clarification_needed")
        self.assertEqual(result["intent"]["judge_method"], "rule")

    def test_s14_structured_action_skips_model(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(lambda *a: model_json("rag_qa")),
        ):
            result = self._dispatch("", action="speed_read", paper_ids=["P1"])
        self.assertEqual(self._calls["n"], 0)
        self.assertEqual(result["route"], "speed_read")
        self.assertEqual(result["intent"]["judge_method"], "rule")

    def test_s15_judge_method_domain_two_values(self):
        # 虚标禁止：全部用例 judge_method ∈ {rule, model}（结构抽查两路径）
        for result in (self._s15_rule(), self._s15_model()):
            self.assertIn(result["intent"]["judge_method"], ("rule", "model"))

    def _s15_rule(self):
        return self._dispatch("P1 用了什么数据集")

    def _s15_model(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True), mock.patch.object(
            llm_client,
            "complete",
            side_effect=self._complete_wrapper(lambda *a: model_json("paper_question", ["P1"])),
        ):
            return self._dispatch("这篇论文的核心观点是什么")

    def test_s16_agent_info_online_declares_model(self):
        self._online()
        with mock.patch.object(agent_service, "INTENT_MODEL_ENABLED", True):
            info = agent_service.agent_info()
        self.assertEqual(info["intent_judge"]["method"], "model")
        self.assertEqual(info["intent_judge"]["mode"], "model_first_rule_fallback")
        self.assertTrue(info["intent_judge"]["model_available"])


if __name__ == "__main__":
    unittest.main()