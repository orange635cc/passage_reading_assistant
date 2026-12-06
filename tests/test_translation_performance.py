"""T161 性能预算与非阻塞验收：双语增量耗时、延迟注入与外发隔离。"""

import os
import time
import unittest
from unittest import mock

from app import card_service, compare_service, qa_service, repo, translate_service
from core.translation import text as ttext
from infra import llm_client
from tests import translation_support as support

BATCH_ID = support.BATCH_ID
PAPERS = ["P1", "P2", "P3", "P4", "P5"]
QUESTION = "method accuracy"
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _p95(values):
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = max(0, int(round(0.95 * (len(ordered) - 1))))
    return ordered[index]


def _measure(action, repeats=5):
    action()
    samples = []
    for _ in range(repeats):
        started = time.perf_counter()
        action()
        samples.append((time.perf_counter() - started) * 1000.0)
    return _p95(samples)


def _read(relative):
    with open(os.path.join(PROJECT_ROOT, relative), "r", encoding="utf-8") as handle:
        return handle.read()


class _WorkspaceCase(unittest.TestCase):
    def setUp(self):
        self._workspace = support.workspace()
        self.tmp = self._workspace.__enter__()
        support.write_service(offline=True, translation_enabled=True)
        self.batch = support.make_batch(BATCH_ID, support.citation_papers(5, 12))

    def tearDown(self):
        self._workspace.__exit__(None, None, None)


class IncrementBudgetTests(_WorkspaceCase):
    def test_card_first_screen_with_full_cache(self):
        card = card_service.generate_card(self.batch, "P1")
        seeded = 0
        for section in card.get("sections", []):
            for item in section.get("items", []):
                if item.get("kind") == "quote":
                    support.seed_translation(BATCH_ID, item["text"])
                    seeded += 1
        self.assertGreater(seeded, 0)
        card_service.generate_card(self.batch, "P1", force_regenerate=True)

        enabled = _measure(lambda: card_service.get_card(BATCH_ID, "P1"))
        support.write_service(translation_enabled=False)
        disabled = _measure(lambda: card_service.get_card(BATCH_ID, "P1"))
        support.write_service(translation_enabled=True)

        self.assertLessEqual(
            max(0.0, enabled - disabled),
            200.0,
            "卡片首屏增量 {:.1f}ms 超过 200ms（enabled={:.1f} disabled={:.1f}）".format(
                enabled - disabled, enabled, disabled
            ),
        )

    def test_card_generation_without_cache(self):
        enabled = _measure(
            lambda: card_service.generate_card(
                self.batch, "P1", force_regenerate=True
            )
        )
        support.write_service(translation_enabled=False)
        disabled = _measure(
            lambda: card_service.generate_card(
                self.batch, "P1", force_regenerate=True
            )
        )
        support.write_service(translation_enabled=True)

        self.assertLessEqual(
            max(0.0, enabled - disabled),
            150.0,
            "卡片生成增量 {:.1f}ms 超过 150ms（enabled={:.1f} disabled={:.1f}）".format(
                enabled - disabled, enabled, disabled
            ),
        )

    def test_qa_response_budget(self):
        enabled = _measure(
            lambda: qa_service.ask(self.batch, QUESTION, mode="retrieval")
        )
        support.write_service(translation_enabled=False)
        disabled = _measure(
            lambda: qa_service.ask(self.batch, QUESTION, mode="retrieval")
        )
        support.write_service(translation_enabled=True)

        self.assertLessEqual(
            max(0.0, enabled - disabled),
            200.0,
            "问答增量 {:.1f}ms 超过 200ms（enabled={:.1f} disabled={:.1f}）".format(
                enabled - disabled, enabled, disabled
            ),
        )

    def test_compare_table_budget(self):
        enabled = _measure(
            lambda: compare_service.generate_table(self.batch, PAPERS)
        )
        support.write_service(translation_enabled=False)
        disabled = _measure(
            lambda: compare_service.generate_table(self.batch, PAPERS)
        )
        support.write_service(translation_enabled=True)

        self.assertLessEqual(
            max(0.0, enabled - disabled),
            250.0,
            "对比表增量 {:.1f}ms 超过 250ms（enabled={:.1f} disabled={:.1f}）".format(
                enabled - disabled, enabled, disabled
            ),
        )


class NonBlockingTests(_WorkspaceCase):
    def test_generation_paths_do_not_emit_outbound(self):
        calls = []

        def slow(*_args, **_kwargs):
            calls.append(1)
            time.sleep(0.2)
            return {
                "status": "skipped",
                "results": {},
                "error_sub": "stub",
                "elapsed_ms": 0,
                "src_chars": 0,
            }

        with mock.patch.object(llm_client, "translate", side_effect=slow):
            started = time.perf_counter()
            card_service.generate_card(self.batch, "P1", force_regenerate=True)
            card_ms = (time.perf_counter() - started) * 1000.0

            started = time.perf_counter()
            qa_service.ask(self.batch, QUESTION, mode="retrieval")
            qa_ms = (time.perf_counter() - started) * 1000.0

            started = time.perf_counter()
            compare_service.generate_table(self.batch, PAPERS)
            table_ms = (time.perf_counter() - started) * 1000.0

        self.assertEqual(calls, [])
        self.assertLessEqual(card_ms, 45000.0)
        self.assertLessEqual(qa_ms, 15000.0)
        self.assertLessEqual(table_ms, 90000.0)

    def test_plan_never_calls_outbound(self):
        slots = [
            translate_service.make_slot(
                "qa", 0, "point", "Paragraph one reports the method.", 0
            ),
            translate_service.make_slot(
                "qa", 0, "point", "Paragraph two reports accuracy.", 1
            ),
        ]
        calls = []

        def fail(*_args, **_kwargs):
            calls.append(1)
            raise AssertionError("plan 不得调用外发通道")

        with mock.patch.object(llm_client, "translate", side_effect=fail):
            planned = translate_service.plan("qa", slots, batch_id=BATCH_ID)

        self.assertEqual(calls, [])
        self.assertEqual(planned["summary"]["total"], 2)

    def test_fill_calls_model_once_and_returns_ok(self):
        support.write_service(offline=False, translation_enabled=True)
        support.write_model(
            address="http://127.0.0.1:9/v1/chat/completions",
            last_test_ok=True,
        )
        source = (
            "This paragraph reports the method with 12 layers and 92.5% accuracy."
        )
        slot = translate_service.make_slot("qa", 0, "point", source, 0)
        planned = translate_service.plan("qa", [slot], batch_id=BATCH_ID)
        self.assertEqual(planned["hits"][slot["slot_id"]]["status"], "pending")

        calls = []

        def fake(_cfg, payload, _src_lang, _dst_lang):
            calls.append(payload)
            return {
                "status": "ok",
                "results": {0: support.translated_text(source, 60)},
                "error_sub": None,
                "elapsed_ms": 1,
                "src_chars": len(source),
            }

        items = [
            {
                "slot_id": slot["slot_id"],
                "source_text": source,
                "text_hash": ttext.text_hash(source),
            }
        ]
        started = time.perf_counter()
        with mock.patch.object(llm_client, "translate", side_effect=fake):
            result = translate_service.fill(repo.load_batch(BATCH_ID), "zh", items)
        elapsed = time.perf_counter() - started

        self.assertEqual(len(calls), 1)
        self.assertEqual(result["results"][slot["slot_id"]]["status"], "ok")
        self.assertEqual(result["budget"]["used_calls"], 1)
        self.assertLessEqual(elapsed, 25.0)

    def test_pending_keeps_original_text_visible(self):
        bilingual = _read("static/js/components/bilingual.js")
        children_at = bilingual.index("const children = [head, source];")
        pending_at = bilingual.index('status === "pending" || status === "stale"')
        self.assertLess(children_at, pending_at)
        self.assertIn(
            'class: "bilingual-foot", text: TRANSLATION_DISCLAIMER', bilingual
        )
        self.assertIn("let collapsed = initialCollapsed;", bilingual)
        for name in ("card", "qa", "compare"):
            view = _read("static/js/views/{}.js".format(name))
            self.assertIn("original:", view)


if __name__ == "__main__":
    unittest.main()