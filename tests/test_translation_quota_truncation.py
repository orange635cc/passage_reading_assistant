"""T157 配额截断专项：外发预算、展示配额与条目完整性。"""

import unittest
from unittest import mock

from app import card_service, compare_service, qa_service, translate_service
from core.translation import (
    LIMITS,
    STATUS_OK,
    STATUS_QUOTA_EXCEEDED,
)
from core.translation import text as ttext
from infra.errors import AppError
from tests.translation_support import (
    BATCH_ID,
    citation_paragraphs,
    make_batch,
    paragraph,
    seed_translation,
    translated_text,
    workspace,
    write_model,
    write_service,
)

QUOTA_HITS = {"task_calls", "task_chars", "item", "card", "table", "answer", "citation"}
BASE_EN = (
    "The proposed method evaluates a stable pipeline on the benchmark corpus "
    "and reports a consistent conclusion for the study. "
)

CARD_TEMPLATES = (
    ("research_question", "We propose a research problem and aim to answer the main question of this study"),
    ("method", "The method uses a framework and an architecture to build the model and the algorithm"),
    ("data", "The dataset and the corpus provide benchmark samples for the experiment data"),
    ("conclusion", "The conclusion and the results outperform the baseline and we find a stable result"),
    ("limitation", "The limitation and the future work note the shortcoming of this study"),
)
VARIANTS = ("alpha", "beta", "gamma", "delta")

TABLE_TEMPLATES = (
    "The approach builds a model framework for the method core",
    "The dataset and corpus cover the sample benchmark in detail",
    "The accuracy and precision indicate a strong metric overall",
    "The conclusion shows the results outperform the baseline clearly",
)


def _filler(size):
    base = "该段描述了研究方法与实验数据，并给出稳定的结论。"
    return (base * (size // len(base) + 1))[:size]


def _outbound_sources(count=20, size=450):
    sources = []
    for index in range(count):
        token = "run" + chr(ord("a") + index)
        text = (token + " " + BASE_EN * 6)[:size]
        sources.append(text)
    return sources


def _card_paragraphs():
    output = []
    for index, (column, text) in enumerate(CARD_TEMPLATES):
        for variant_index, variant in enumerate(VARIANTS):
            output.append(
                paragraph(
                    text + " Variant " + variant + " extends the discussion",
                    page=index + 1,
                    para=variant_index + 1,
                )
            )
    return output


def _table_papers():
    papers = []
    for index in range(5):
        paragraphs = [
            paragraph(text + " for paper group " + str(index + 1), page=line + 1, para=1)
            for line, text in enumerate(TABLE_TEMPLATES)
        ]
        papers.append(
            {
                "paper_id": "P{}".format(index + 1),
                "title": "Paper {}".format(index + 1),
                "paragraphs": paragraphs,
                "page_count": len(paragraphs),
            }
        )
    return papers


def _qa_paragraphs():
    return citation_paragraphs(12)


def _flatten_card(card):
    return [item for section in card["sections"] for item in section["items"]]


class OutboundBudgetTests(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        self.batch = make_batch(
            BATCH_ID,
            [{"paper_id": "P1", "title": "Paper One", "paragraphs": _qa_paragraphs()}],
        )

    def tearDown(self):
        self._ws.__exit__(None, None, None)

    def _enable(self):
        write_service(offline=False, translation_enabled=True)
        write_model(
            address="http://127.0.0.1:9/v1/chat/completions",
            credential="secret",
            model="default",
            last_test_ok=True,
        )

    def _slots(self, sources):
        slots = []
        for index, source in enumerate(sources):
            slots.append(
                translate_service.make_slot("card", "P1", "method", source, index, index=index)
            )
        translate_service.plan("card", slots, batch_id=BATCH_ID)
        return slots

    def test_request_segment_and_task_limits(self):
        self._enable()
        sources = _outbound_sources(count=20, size=450)
        slots = self._slots(sources)
        calls = []

        def fake_translate(cfg, payload, src_lang, dst_lang):
            calls.append([dict(item) for item in payload])
            return {
                "status": "ok",
                "results": {
                    index: translated_text(item["text"], 100)
                    for index, item in enumerate(payload)
                },
            }

        items = [
            {
                "slot_id": slot["slot_id"],
                "text_hash": ttext.text_hash(slot["source_text"]),
                "source_text": slot["source_text"],
            }
            for slot in slots
        ]
        with mock.patch("infra.llm_client.translate", side_effect=fake_translate) as patched:
            result = translate_service.fill(BATCH_ID, None, items)

        budget = result["budget"]
        self.assertEqual(patched.call_count, 3)
        self.assertLessEqual(budget["used_calls"], LIMITS["task_calls"])
        self.assertLessEqual(budget["used_chars"], LIMITS["task_chars"])
        self.assertEqual(budget["used_chars"], sum(item["char_count"] for item in slots[:18]))
        for payload in calls:
            self.assertLessEqual(
                sum(item["char_count"] for item in payload), LIMITS["request_chars"]
            )
            for item in payload:
                self.assertLessEqual(item["char_count"], LIMITS["segment_chars"])
        self.assertEqual(sum(1 for value in result["results"].values() if value["status"] == STATUS_OK), 18)
        exceeded = [value for value in result["results"].values() if value["status"] == STATUS_QUOTA_EXCEEDED]
        self.assertEqual(len(exceeded), 2)
        for value in exceeded:
            self.assertIn(value["quota_hit"], QUOTA_HITS)
            self.assertEqual(value["quota_hit"], "task_calls")
        self.assertEqual(len(result["untranslated"]), 2)

    def test_oversize_item_hits_item_quota(self):
        self._enable()
        source = ("Method note " + BASE_EN * 80)[:3200]
        slots = self._slots([source])
        items = [
            {
                "slot_id": slots[0]["slot_id"],
                "text_hash": ttext.text_hash(source),
                "source_text": source,
            }
        ]
        with mock.patch("infra.llm_client.translate") as patched:
            result = translate_service.fill(BATCH_ID, None, items)
        self.assertEqual(patched.call_count, 0)
        value = result["results"]["card:P1:method:0"]
        self.assertEqual(value["status"], STATUS_QUOTA_EXCEEDED)
        self.assertEqual(value["quota_hit"], "item")
        self.assertEqual(result["budget"]["used_calls"], 0)
        self.assertEqual(result["budget"]["used_chars"], 0)

    def test_total_chars_cap_rejects_before_sending(self):
        self._enable()
        sources = _outbound_sources(count=20, size=452)
        slots = self._slots(sources)
        items = [
            {
                "slot_id": slot["slot_id"],
                "text_hash": ttext.text_hash(slot["source_text"]),
                "source_text": slot["source_text"],
            }
            for slot in slots
        ]
        self.assertGreater(sum(item["char_count"] for item in slots), LIMITS["task_chars"])
        with mock.patch("infra.llm_client.translate") as patched:
            with self.assertRaises(AppError) as caught:
                translate_service.fill(BATCH_ID, None, items)
        self.assertEqual(caught.exception.code, "E_FIELD_INVALID")
        self.assertEqual(caught.exception.detail["sub"], "too_large")
        self.assertEqual(patched.call_count, 0)


class CardQuotaTests(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        self.batch = make_batch(
            BATCH_ID,
            [{"paper_id": "P1", "title": "Paper One", "paragraphs": _card_paragraphs()}],
        )

    def tearDown(self):
        self._ws.__exit__(None, None, None)

    def test_card_quota_truncates_from_tail(self):
        write_service(offline=True, translation_enabled=False)
        baseline = card_service.generate_card(self.batch, "P1")
        baseline_items = _flatten_card(baseline)
        self.assertEqual(len(baseline_items), 15)
        self.assertFalse(any(item["kind"] == "missing" for item in baseline_items))

        for item in baseline_items:
            seed_translation(BATCH_ID, item["text"], text=_filler(420))
        write_service(offline=True, translation_enabled=True)
        card = card_service.generate_card(self.batch, "P1", force_regenerate=True)

        items = _flatten_card(card)
        self.assertEqual(len(items), len(baseline_items))
        self.assertEqual(
            [item["text"] for item in items], [item["text"] for item in baseline_items]
        )
        statuses = [item["translation"]["status"] for item in items]
        self.assertEqual(statuses.count(STATUS_OK), 7)
        self.assertEqual(statuses.count(STATUS_QUOTA_EXCEEDED), 8)
        self.assertEqual(statuses, [STATUS_OK] * 7 + [STATUS_QUOTA_EXCEEDED] * 8)

        for item in items[:7]:
            self.assertLessEqual(len(item["translation"]["text"]), LIMITS["item"])
            self.assertTrue(item["translation"]["truncated"])
            self.assertEqual(item["translation"]["chars"], LIMITS["item"])
        for item in items[7:]:
            self.assertIsNone(item["translation"]["text"])
            self.assertEqual(item["translation"]["chars"], 0)

        summary = card["translation_summary"]
        self.assertEqual(summary["total"], 15)
        self.assertEqual(summary["ok"], 7)
        self.assertEqual(summary["quota_exceeded"], 8)
        self.assertEqual(summary["chars"], 7 * LIMITS["item"])
        self.assertEqual(summary["card_used"] if "card_used" in summary else summary["chars"], summary["chars"])


class TableQuotaTests(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        self.batch = make_batch(BATCH_ID, _table_papers())
        self.papers = ["P{}".format(index + 1) for index in range(5)]

    def tearDown(self):
        self._ws.__exit__(None, None, None)

    def test_table_quota_truncates_from_tail(self):
        write_service(offline=True, translation_enabled=False)
        baseline = compare_service.generate_table(self.batch, self.papers)
        baseline_texts = {
            (dimension, paper_id): baseline["cells"][dimension][paper_id]["text"]
            for dimension in compare_service.DIMENSIONS
            for paper_id in self.papers
        }
        self.assertEqual(len(baseline_texts), 20)
        for text in baseline_texts.values():
            self.assertNotEqual(text, "论文未提及")

        for text in set(baseline_texts.values()):
            seed_translation(BATCH_ID, text, text=_filler(420))
        write_service(offline=True, translation_enabled=True)
        table = compare_service.generate_table(self.batch, self.papers)

        ordered = [
            (dimension, paper_id)
            for dimension in compare_service.DIMENSIONS
            for paper_id in self.papers
        ]
        self.assertEqual(len(ordered), 20)
        for dimension, paper_id in ordered:
            cell = table["cells"][dimension][paper_id]
            self.assertEqual(cell["text"], baseline_texts[(dimension, paper_id)])
        statuses = [
            table["cells"][dimension][paper_id]["translation"]["status"]
            for dimension, paper_id in ordered
        ]
        self.assertEqual(statuses, [STATUS_OK] * 15 + [STATUS_QUOTA_EXCEEDED] * 5)

        summary = table["translation_summary"]
        self.assertEqual(summary["total"], 20)
        self.assertEqual(summary["ok"], 15)
        self.assertEqual(summary["quota_exceeded"], 5)
        self.assertEqual(summary["chars"], 15 * LIMITS["item"])
        self.assertEqual(summary["table_used"] if "table_used" in summary else summary["chars"], summary["chars"])
        self.assertEqual(table["caveats"], [])


class QaQuotaTests(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        self.batch = make_batch(
            BATCH_ID,
            [{"paper_id": "P1", "title": "Paper One", "paragraphs": _qa_paragraphs()}],
        )

    def tearDown(self):
        self._ws.__exit__(None, None, None)

    def _baseline(self, max_quotes=None):
        write_service(offline=True, translation_enabled=False)
        return qa_service.ask(self.batch, "method", mode="retrieval", max_quotes=max_quotes)

    def test_answer_budget_truncates_points_in_order(self):
        baseline = self._baseline()
        self.assertEqual(len(baseline["points"]), 6)
        self.assertEqual(len(baseline["citations"]), 6)
        for item in baseline["points"]:
            seed_translation(BATCH_ID, item["text"], text=_filler(420))
        write_service(offline=True, translation_enabled=True)
        result = qa_service.ask(self.batch, "method", mode="retrieval")

        self.assertEqual(len(result["points"]), len(baseline["points"]))
        self.assertEqual(len(result["citations"]), len(baseline["citations"]))
        self.assertEqual(
            [item["text"] for item in result["points"]],
            [item["text"] for item in baseline["points"]],
        )
        self.assertEqual(
            [item["quote"] for item in result["citations"]],
            [item["quote"] for item in baseline["citations"]],
        )
        statuses = [item["translation"]["status"] for item in result["points"]]
        self.assertEqual(statuses, [STATUS_OK] * 4 + [STATUS_QUOTA_EXCEEDED] * 2)
        for item in result["points"][:4]:
            self.assertLessEqual(len(item["translation"]["text"]), LIMITS["item"])
            self.assertEqual(item["translation"]["chars"], LIMITS["item"])
        for item in result["points"][4:]:
            self.assertIsNone(item["translation"]["text"])
        for citation in result["citations"]:
            self.assertEqual(citation["translation_status"], STATUS_QUOTA_EXCEEDED)
            self.assertIsNone(citation["quote_translation"])
            self.assertEqual(citation["translation_meta"]["chars"], 0)

        summary = result["translation_summary"]
        self.assertEqual(summary["total"], 12)
        self.assertEqual(summary["ok"], 4)
        self.assertEqual(summary["quota_exceeded"], 8)
        self.assertEqual(summary["chars"], 4 * LIMITS["item"])

    def test_citation_budget_truncates_tail(self):
        sources = [item["text"] for item in self._baseline(max_quotes=6)["points"]]
        for source in sources:
            seed_translation(BATCH_ID, source, text=_filler(320))
        write_service(offline=True, translation_enabled=True)

        slots = [
            translate_service.make_slot("qa", 0, "point", sources[0], 0, index=0)
        ]
        for index, source in enumerate(sources):
            slots.append(
                translate_service.make_slot(
                    "citation", "P1-1-{}".format(index + 1), "quote", source, index + 1
                )
            )
        planned = translate_service.plan("qa", slots, batch_id=BATCH_ID)
        hits = [planned["hits"][slot["slot_id"]] for slot in slots]
        self.assertEqual(hits[0]["status"], STATUS_OK)
        self.assertEqual(
            [hit["status"] for hit in hits[1:]],
            [STATUS_OK] * 3 + [STATUS_QUOTA_EXCEEDED] * 3,
        )
        self.assertEqual([hit.get("quota_hit") for hit in hits[1:4]], [None, None, None])
        self.assertEqual(
            {hit.get("quota_hit") for hit in hits[4:]}, {"citation"}
        )
        summary = planned["summary"]
        self.assertEqual(summary["total"], 7)
        self.assertEqual(summary["ok"], 4)
        self.assertEqual(summary["quota_exceeded"], 3)
        self.assertEqual(summary["chars"], 4 * 320)


if __name__ == "__main__":
    unittest.main()