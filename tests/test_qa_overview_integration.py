"""问答概览集成测试（r10 组6·6.2）：ask 全链路 + Agent 入口一致。"""

import os
import tempfile
import time
import unittest
from unittest import mock

import app.agent_service as agent_service
import app.qa_service as qa_service
import tests.translation_support as support
from app import batch_service, ingest_service, tasks
from infra import llm_client
from infra.store import init_workspace, paths
from tests.fixtures import make_fixtures

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _wait_task(task_id, timeout_seconds=120):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        record = tasks.get_task(task_id)
        if record and record["status"] in ("completed", "failed"):
            return record
        time.sleep(0.1)
    return tasks.get_task(task_id)


class QaOverviewIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        make_fixtures.ensure()
        cls.tmp = tempfile.mkdtemp(prefix="r10_qaov_")
        paths._DATA_DIR = cls.tmp
        support.reset_runtime()
        init_workspace(cls.tmp)
        support.write_service(offline=True)
        cls.batch = batch_service.create_batch("概览集成批次")
        cls.bid = cls.batch["batch_id"]
        for fixture in ("simple_en.pdf", "two_columns.pdf"):
            with open(os.path.join(PROJECT_ROOT, "tests", "fixtures", fixture), "rb") as handle:
                data = handle.read()
            resp = ingest_service.ingest_async(cls.bid, data, fixture)
            record = _wait_task(resp["task_id"])
            assert record["status"] == "completed", record
        cls.batch = batch_service.get_batch(cls.bid)

    @classmethod
    def tearDownClass(cls):
        support.reset_runtime()

    def test_overview_question_returns_evidence(self):
        result = qa_service.ask(self.batch, "讲的什么东西", paper_ids=["P1"])
        self.assertEqual(result["retrieval_strategy"], "overview")
        self.assertTrue(result["groups"])
        self.assertTrue(result["citations"])
        for citation in result["citations"]:
            self.assertEqual(citation["paper_id"], "P1")
            self.assertIn("page", citation)

    def test_english_overview_question(self):
        result = qa_service.ask(self.batch, "What is the main idea", paper_ids=["P1"])
        self.assertEqual(result["retrieval_strategy"], "overview")
        self.assertTrue(result["groups"])

    def test_normal_question_lexical_path_unchanged(self):
        result = qa_service.ask(self.batch, "这篇论文的方法是什么", paper_ids=["P1"])
        self.assertEqual(result["retrieval_strategy"], "lexical")
        # 输出结构与词面路径既有口径逐键一致（键集合不变）
        for key in ("mode", "degraded", "scope", "groups", "points", "citations", "notice", "record_id"):
            self.assertIn(key, result)

    def test_irrelevant_question_out_of_scope_no_model(self):
        with mock.patch.object(
            llm_client, "complete", side_effect=AssertionError("不应调用模型")
        ):
            result = qa_service.ask(self.batch, "请预测明天上证指数涨跌", paper_ids=["P1"])
        self.assertEqual(result["scope"]["determination"], "out_of_scope")
        self.assertFalse(result["groups"])

    def test_offline_overview_local_retrieval(self):
        with mock.patch.object(
            llm_client, "complete", side_effect=AssertionError("离线不得调用模型")
        ):
            result = qa_service.ask(self.batch, "讲的什么东西", paper_ids=["P1"])
        self.assertEqual(result["retrieval_strategy"], "overview")
        self.assertTrue(result["groups"])

    def test_two_papers_both_answered(self):
        result = qa_service.ask(self.batch, "讲的什么东西", paper_ids=["P1", "P2"])
        paper_ids_answered = {group["paper_id"] for group in result["groups"]}
        self.assertEqual(paper_ids_answered, {"P1", "P2"})

    def test_agent_entry_consistent_with_direct(self):
        # OV-9：同一概览问题经 Agent RAG 路由与直连 ask 底层一致
        direct = qa_service.ask(self.batch, "讲的什么东西", paper_ids=["P1"])
        via_agent = agent_service.dispatch_agent(
            self.bid,
            text="讲的什么东西",
            paper_ids=["P1"],
            trigger_source="test_script",
            environment="test",
        )
        self.assertEqual(via_agent["route"], "rag_qa")
        agent_result = via_agent.get("result") or {}
        self.assertEqual(agent_result.get("retrieval_strategy"), "overview")
        self.assertEqual(
            len(agent_result.get("groups") or []), len(direct["groups"])
        )

    def test_record_contains_strategy(self):
        qa_service.ask(self.batch, "What is the main idea", paper_ids=["P1"])
        records = qa_service.list_qa_records(self.bid)
        strategies = {r.get("strategy") for r in records}
        self.assertIn("overview", strategies)
        self.assertIn("lexical", strategies)


if __name__ == "__main__":
    unittest.main()