import json
import unittest
from unittest.mock import patch

from app import conversation_service as conversation
from infra.errors import AppError


class ConversationTests(unittest.TestCase):
    papers = [{"paper_id": "P1", "title": "LayoutGPT: Compositional Visual Planning", "status": "readable"},
              {"paper_id": "P2", "title": "SAGE: Scalable Agentic 3D Scene Generation", "status": "readable"}]

    def test_attached_quotes_and_question_survive_planner_transport_budget(self):
        papers = [{"paper_id": f"P{i}", "title": "论文标题" * 40} for i in range(1, 6)]
        quotes = [{"paper_id": f"P{i}", "page": i, "para": None, "quote": "引文" * 99 + str(i)} for i in range(1, 4)]
        question = "请解释这里" + "？" * 490
        prompt = conversation.build_prompt(question, papers, ["P1"],
                                           [{"role": "user", "text": "旧话题" * 160}] * 8, quotes)
        self.assertLessEqual(len(prompt), conversation.llm_client.MAX_PROMPT_CHARS)
        for quote in quotes:
            self.assertIn(quote["quote"], prompt)
        self.assertTrue(prompt.endswith(question))

    def test_quote_scope_precedes_stale_selection_and_history_in_fallback(self):
        quotes = [{"paper_id": "P2", "page": 1, "para": 1, "quote": "The method plans a layout."}]
        ops, _ = conversation.fallback_plan("这篇里的这句话什么意思", ["P1", "P2"], ["P1"],
                                            [{"role": "user", "text": "P1的方法呢"}], self.papers, quotes)
        self.assertEqual(ops[0]["paper_ids"], ["P2"])
        self.assertEqual(ops[0]["action"], "ask")

    def test_bulk_cards_expand_without_dropping_followup_tools(self):
        raw = json.dumps({"operations": [{"action": "speed_read", "paper_ids": ["P1", "P2"]},
                                         {"action": "compare", "paper_ids": ["P1", "P2"]}]})
        ops, _ = conversation.parse_plan(raw, ["P1", "P2"])
        self.assertEqual([op["action"] for op in ops], ["speed_read", "speed_read", "compare"])

    def test_unregistered_tools_and_unknown_papers_are_rejected(self):
        for op in ({"action": "shell", "paper_ids": ["P1"]}, {"action": "ask", "paper_ids": ["P9"]},
                   {"action": "compare", "paper_ids": ["P1"]}, {"action": "ask", "paper_ids": [["P1"]]}):
            with self.subTest(op=op), self.assertRaises(ValueError):
                conversation.parse_plan(json.dumps({"operations": [op]}), ["P1", "P2"])

    def test_followup_reuses_recent_paper_and_defaults_to_question(self):
        ops, _ = conversation.fallback_plan("它的局限呢", ["P1", "P2"], [],
                                           [{"role": "user", "text": "读一下P2"}])
        self.assertEqual(ops[0]["paper_ids"], ["P2"])
        self.assertEqual(ops[0]["action"], "ask")

    def test_no_selection_is_not_a_reason_to_refuse(self):
        ops, message = conversation.fallback_plan("讲讲用了什么办法", ["P1", "P2"], [], [])
        self.assertEqual(ops[0]["paper_ids"], ["P1", "P2"])
        self.assertNotIn("不明确", message)

    def test_local_fallback_resolves_title_instead_of_generating_all_cards(self):
        ops, _ = conversation.fallback_plan("给SAGE整张卡片", ["P1", "P2"], ["P1"], [], self.papers)
        self.assertEqual(len(ops), 1)
        self.assertEqual(ops[0]["paper_ids"], ["P2"])

    def test_model_can_resolve_title_despite_unrelated_selection(self):
        plan = {"operations": [{"action": "metadata_query", "paper_ids": ["P2"]}]}
        with patch.object(conversation.repo, "load_batch", return_value={"papers": self.papers}), \
             patch.object(conversation.config_service, "model_config_internal", return_value={"enabled": True}), \
             patch.object(conversation.llm_client, "complete", return_value=json.dumps(plan)) as llm, \
             patch("app.agent_service.AgentSession") as session:
            session.return_value.dispatch.return_value = {"route": "metadata_query", "status": "success", "intent": {"paper_ids": ["P2"]}}
            answer = conversation.dispatch("b_test", "SAGE谁写的来着", ["P1"])
            self.assertEqual(answer["planner"], "model")
            self.assertEqual(session.call_args.kwargs["paper_ids"], ["P2"])
            self.assertIn("SAGE", llm.call_args.args[1])

    def test_model_failure_falls_back_without_generic_clarification(self):
        with patch.object(conversation.repo, "load_batch", return_value={"papers": self.papers}), \
             patch.object(conversation.config_service, "model_config_internal", return_value={"enabled": True}), \
             patch.object(conversation.llm_client, "complete", side_effect=AppError("E_MODEL_UNAVAILABLE")), \
             patch("app.agent_service.AgentSession") as session:
            session.return_value.dispatch.return_value = {"route": "rag_qa", "status": "success", "intent": {"paper_ids": ["P1", "P2"]}}
            answer = conversation.dispatch("b_test", "讲讲有哪些不足")
            self.assertEqual(answer["planner"], "local")
            self.assertEqual(len(answer["responses"]), 1)

    def test_prompt_preserves_current_request_and_history_within_budget(self):
        history = [{"role": "user", "text": "P2 " + "a" * 497}] * 8
        prompt = conversation.build_prompt("请比较这两篇" + "?" * 480, self.papers, ["P1", "P2"], history)
        self.assertLessEqual(len(prompt), 3000)
        self.assertTrue(prompt.endswith("?" * 480))

    def test_empty_library_asks_for_upload_in_plain_language(self):
        ops, message = conversation.fallback_plan("帮我读论文", [], [], [])
        self.assertFalse(ops)
        self.assertIn("上传", message)

    def test_compound_plan_executes_in_order_and_preserves_other_results_on_failure(self):
        plan = {"operations": [{"action": "speed_read", "paper_ids": ["P1"]},
                               {"action": "metadata_query", "paper_ids": ["P2"], "filters": {"author": "SAGE"}}]}
        with patch.object(conversation.repo, "load_batch", return_value={"papers": self.papers}), \
             patch.object(conversation.config_service, "model_config_internal", return_value={"enabled": True}), \
             patch.object(conversation.llm_client, "complete", return_value=json.dumps(plan)), \
             patch("app.agent_service.AgentSession") as session:
            session.return_value.dispatch.side_effect = [AppError("E_MODEL_UNAVAILABLE"),
                {"route": "metadata_query", "status": "success", "result": {"total": 1}}]
            answer = conversation.dispatch("b_test", "给P1做卡片，再看看SAGE谁写的")
            self.assertEqual([r["status"] for r in answer["responses"]], ["failed", "success"])
            self.assertEqual(session.call_args_list[1].kwargs["filters"], {})
            self.assertEqual(answer["responses"][1]["intent"]["paper_ids"], ["P2"])

    def test_real_metadata_tools_execute_for_both_papers(self):
        import tempfile
        from app import batch_service, repo
        from infra.store import init_workspace, paths
        old_dir = paths._DATA_DIR
        try:
            with tempfile.TemporaryDirectory() as directory:
                init_workspace(directory)
                batch = batch_service.create_batch("conversation")
                batch["papers"] = [dict(p, version=1) for p in self.papers]
                repo.save_batch(batch)
                for paper in self.papers:
                    repo.save_paper(batch["batch_id"], paper["paper_id"], {
                        "meta": {"title": paper["title"], "authors": [paper["paper_id"] + " Author"]}})
                with patch.object(conversation.config_service, "model_config_internal", return_value={"enabled": False}):
                    answer = conversation.dispatch(batch["batch_id"], "P1和P2的作者是谁")
                data = answer["responses"][0]
                self.assertEqual(data["result"]["total"], 2)
                self.assertEqual(data["tool_calls"][0]["tool"], "metadata_query")
                self.assertEqual(data["intent"]["paper_ids"], ["P1", "P2"])
        finally:
            paths._DATA_DIR = old_dir

    def test_history_is_bounded_and_validated(self):
        history = conversation.normalize_history([{"role": "user", "text": "x" * 1000}] * 100)
        self.assertEqual(len(history), 8)
        self.assertEqual(len(history[0]["text"]), 500)
        with self.assertRaises(AppError):
            conversation.normalize_history("bad")
