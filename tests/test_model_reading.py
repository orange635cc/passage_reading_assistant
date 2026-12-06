import json
import re
import tempfile
import unittest
from unittest.mock import patch

from app import model_reading as reading, repo, batch_service, card_service, qa_service
from infra import llm_client
from infra.errors import AppError
from infra.store import init_workspace, paths

TEXT = "Our method plans a global layout and then refines each local object. We evaluate 120 prompts and report better spatial consistency."


class Context:
    def is_readable(self, pid): return pid in ("P1", "P2")
    def page_count(self, pid): return 1
    def paragraphs(self, pid): return [{"page": 1, "para": 1, "text": TEXT}]
    def paragraph(self, pid, page, para): return TEXT if page == para == 1 else None


def point(sid="S1"):
    return {"text": "该方法先规划全局布局，再细化每个对象的位置，将全局关系与局部修正结合起来。", "evidence": [{"id": sid, "quote": TEXT[:66]}]}


class ModelReadingTests(unittest.TestCase):
    def setUp(self):
        self.old_dir = paths._DATA_DIR
        self.directory = tempfile.TemporaryDirectory()
        init_workspace(self.directory.name)
        self.batch = batch_service.create_batch("model reading")
        self.batch["papers"] = [dict(paper_id=pid, title="Paper " + pid, status="readable", version=1) for pid in ("P1", "P2")]
        repo.save_batch(self.batch)
        for pid in ("P1", "P2"):
            repo.save_paper(self.batch["batch_id"], pid, {"version": 1, "meta": {"title": "Paper " + pid}})
        self.config = patch.object(reading.config_service, "model_config_internal", return_value={"address": "https://example.test/chat", "offline": False, "enabled": False})
        self.context = patch.object(reading.repo, "build_context", return_value=Context())
        self.config.start()
        self.context.start()

    def tearDown(self):
        self.context.stop()
        self.config.stop()
        paths._DATA_DIR = self.old_dir
        self.directory.cleanup()

    def test_question_returns_model_explanation_instead_of_quotes(self):
        with patch.object(llm_client, "read_papers", return_value=json.dumps({"answer": [point()]})) as model:
            result = qa_service.ask(self.batch, "这个方法如何工作？", ["P1"], mode="model")
        self.assertEqual(result["mode"], "model_reading")
        self.assertEqual(result["points"][0]["kind"], "summary")
        self.assertNotEqual(result["points"][0]["text"], TEXT)
        self.assertTrue(result["citations"][0]["verified"])
        self.assertIn(TEXT, model.call_args.args[1])
        self.assertEqual(result["citations"][0]["title"], "Paper P1")

    def test_agent_quote_reaches_planner_and_answer_despite_wrong_planned_scope(self):
        from app import conversation_service
        quotes = [{"paper_id": "P2", "page": 1, "para": 1, "quote": TEXT[:66]}]
        plan = {"operations": [{"action": "ask", "paper_ids": ["P1"], "question": "解释这句话的方法机制"}]}
        with patch.object(llm_client, "complete", return_value=json.dumps(plan)) as planner, \
             patch.object(llm_client, "read_papers", return_value=json.dumps({"answer": [point("S2")]})) as model:
            result = conversation_service.dispatch(self.batch["batch_id"], "这段到底什么意思？", ["P1"],
                                                  history=[{"role": "user", "text": "继续读P1"}], quotes=quotes)
        planning_prompt = planner.call_args.args[1]
        answering_prompt = model.call_args.args[1]
        for prompt in (planning_prompt, answering_prompt):
            self.assertIn(quotes[0]["quote"], prompt)
            self.assertIn('"paper_id": "P2"' if prompt == answering_prompt else '"paper_id":"P2"', prompt)
        self.assertIn("这段到底什么意思", planning_prompt)
        response = result["responses"][0]
        self.assertEqual(response["status"], "success")
        self.assertIn("P2", response["intent"]["paper_ids"])
        self.assertEqual(response["result"]["citations"][0]["paper_id"], "P2")

    def test_no_keyword_hit_still_calls_model(self):
        with patch.object(llm_client, "read_papers", return_value=json.dumps({"answer": [point()]})) as model:
            qa_service.ask(self.batch, "它为啥这么设计呀？", ["P1"], mode="model")
        self.assertEqual(model.call_count, 1)

    def test_model_failure_does_not_return_retrieval_success(self):
        with patch.object(llm_client, "read_papers", side_effect=AppError("E_READING_FAILED")):
            with self.assertRaises(AppError) as caught:
                qa_service.ask(self.batch, "概括一下", ["P1"], mode="model")
        self.assertEqual(caught.exception.code, "E_READING_FAILED")

    def test_fabricated_source_or_quote_is_rejected(self):
        for evidence in ([{"id": "S9", "quote": TEXT}], [{"id": "S1", "quote": "nonexistent claim"}]):
            bad = {"text": "断言", "evidence": evidence}
            with self.subTest(evidence=evidence), patch.object(llm_client, "read_papers", return_value=json.dumps({"answer": [bad]})):
                with self.assertRaises(AppError): reading.answer(self.batch, "方法是什么", ["P1"])

    def test_card_is_model_written_and_old_excerpt_cache_is_not_reused(self):
        old = {"card_id": "c_old", "header": {"paper_id": "P1"}, "status": "valid", "mode": "retrieval_classify", "version": 1}
        repo.save_card(self.batch["batch_id"], old)
        raw = {"sections": [{"name": name, "items": [point()]} for name in reading.COLUMN_ORDER]}
        with patch.object(llm_client, "read_papers", return_value=json.dumps(raw)) as model:
            card = card_service.generate_card(self.batch, "P1", model_reading=True)
        self.assertEqual(card["mode"], "model_reading")
        self.assertNotEqual(card["card_id"], "c_old")
        self.assertEqual(card["sections"][1]["items"][0]["kind"], "summary")
        self.assertEqual(model.call_count, 1)

    def test_invalid_card_does_not_replace_existing_card(self):
        old = {"card_id": "c_old", "header": {"paper_id": "P1"}, "status": "valid", "mode": "retrieval_classify"}
        repo.save_card(self.batch["batch_id"], old)
        with patch.object(llm_client, "read_papers", return_value='{"sections": []}'):
            with self.assertRaises(AppError): reading.card(self.batch, "P1")
        self.assertEqual(card_service._find_valid_card(self.batch["batch_id"], "P1")["card_id"], "c_old")

    def test_comparison_cannot_cite_other_paper_in_a_cell(self):
        raw = {"cells": {d: {"P1": point(), "P2": point("S1")} for d in ("method", "dataset", "metric", "conclusion")}}
        with patch.object(llm_client, "read_papers", return_value=json.dumps(raw)):
            with self.assertRaises(AppError): reading.comparison(self.batch, ["P1", "P2"])

    def test_comparison_contains_explanations_and_cross_paper_summary(self):
        raw = {"cells": {d: {"P1": point(), "P2": point("S2")} for d in ("method", "dataset", "metric", "conclusion")}, "summary": [point()]}
        with patch.object(llm_client, "read_papers", return_value=json.dumps(raw)):
            result = reading.comparison(self.batch, ["P1", "P2"])
        self.assertEqual(result["mode"], "model_reading")
        self.assertTrue(result["summary"][0]["citations"])

    def test_offline_or_missing_config_fails_clearly(self):
        for cfg in ({"offline": True, "address": "https://example.test"}, {"offline": False}):
            with patch.object(reading.config_service, "model_config_internal", return_value=cfg), self.assertRaises(AppError) as caught:
                reading.answer(self.batch, "为什么", ["P1"])
            self.assertEqual(caught.exception.code, "E_READING_CONFIG")

    def test_long_context_is_not_cut_to_3000_characters(self):
        prompt = "source " * 2000 + "END_OF_PAPER"
        body = json.dumps({"choices": [{"message": {"content": '{"answer":[]}'}}]})
        with patch.object(llm_client, "_post_json", return_value=body) as post:
            llm_client.read_papers({"offline": False, "address": "https://example.test"}, prompt)
        payload = post.call_args.args[1]
        self.assertTrue(payload["messages"][1]["content"].endswith("END_OF_PAPER"))
        self.assertEqual(post.call_args.kwargs["read_timeout"], 90)

    def test_whitespace_only_quote_variation_is_recovered(self):
        self.assertEqual(reading._original_quote("First\n  second third", "First second"), "First\n  second")

    def test_source_id_only_is_resolved_to_verified_original_text(self):
        sources = {"S1": {"paper_id": "P1", "page": 1, "para": 1, "text": TEXT}}
        result = reading.validated_point({"text": "方法先进行全局规划，再细化局部对象。", "evidence": [{"id": "S1"}]}, sources, Context())
        self.assertEqual(result["citations"][0]["quote"], TEXT)
        self.assertTrue(result["citations"][0]["verified"])
        with self.assertRaises(AppError):
            reading.validated_point({"text": "错误论文", "evidence": [{"id": "S1"}]}, sources, Context(), "P2")

    def test_unsupported_point_cannot_be_an_uncited_affirmative_claim(self):
        with self.assertRaises(AppError): reading.validated_point({"text": "性能提高一倍", "unsupported": True}, {}, None)

    def test_long_document_parts_keep_source_ids_and_all_text(self):
        sources = {"S1": {"paper_id": "P1", "page": 1, "para": 1, "text": "abcdef" * 80},
                   "S2": {"paper_id": "P1", "page": 2, "para": 1, "text": "LAST_PAGE"}}
        with patch.object(reading, "PART_BUDGET", 100):
            chunks = list(reading.parts(sources))
        self.assertTrue(all(len(part) <= 100 for part in chunks))
        self.assertTrue(all(part.startswith("[S") for part in chunks))
        joined = "".join(re.sub(r"\[S\d+\|P\d+\|第\d+页\|段\d+\] |\n", "", p) for p in chunks)
        self.assertEqual(joined, sources["S1"]["text"] + sources["S2"]["text"])

    def test_deepseek_structured_reading_disables_thinking_explicitly(self):
        body = json.dumps({"choices": [{"message": {"content": '{"answer":[]}'}}]})
        with patch.object(llm_client, "_post_json", return_value=body) as post:
            llm_client.read_papers({"offline": False, "address": "https://api.deepseek.com/chat/completions"}, "paper")
        self.assertEqual(post.call_args.args[1]["thinking"], {"type": "disabled"})

    def test_vision_output_budget_is_not_consumed_by_reasoning(self):
        body = json.dumps({"choices": [{"message": {"content": 'SAGE paper content'}}]})
        with patch.object(llm_client, "_post_json", return_value=body) as post:
            result = llm_client.complete_vision({"offline": False, "address": "https://api.deepseek.com/chat/completions"}, "Read page", [])
        self.assertEqual(result, 'SAGE paper content')
        self.assertEqual(post.call_args.args[1]["thinking"], {"type": "disabled"})
        self.assertGreater(post.call_args.args[1]["max_tokens"], 1200)

    def test_truncated_model_output_is_not_reported_as_a_write_failure(self):
        body = json.dumps({"choices": [{"finish_reason": "length", "message": {"content": '{"cells":'}}]})
        with patch.object(llm_client, "_post_json", return_value=body), self.assertRaises(AppError) as caught:
            llm_client.read_papers({"offline": False, "address": "https://example.test"}, "papers")
        self.assertEqual(caught.exception.code, "E_READING_FAILED")
        self.assertIn("截断", caught.exception.message)

    def test_long_reading_has_distinct_notes_and_final_answer_stages(self):
        sources = {"S1": {"paper_id": "P1", "page": 1, "para": 1, "text": TEXT * 20}}
        prompts = []
        def reply(cfg, prompt):
            prompts.append(prompt)
            return json.dumps({"notes": [point(), {"text": "其它论文不在本部分，后续再综合"}]} if "当前阶段只输出阅读笔记JSON" in prompt else {"answer": [point()]})
        with patch.object(reading, "CONTEXT_BUDGET", 1800), patch.object(reading, "PART_BUDGET", 1500), \
             patch.object(llm_client, "read_papers", side_effect=reply):
            result = reading.read({}, '最终输出格式 {"answer":[条目]}', sources)
        self.assertIn("answer", result)
        self.assertGreater(len(prompts), 2)
        for prompt in prompts[:-1]:
            self.assertIn("禁止输出cells、sections或answer", prompt)
        self.assertIn("已核对阅读笔记", prompts[-1])
        self.assertNotIn("其它论文不在本部分", prompts[-1])
