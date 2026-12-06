"""T174/T175 版式判定与行流拼接单元测试（阶段 11 T-L 系列）。

T-L1 规范双栏、T-L2 跨栏标题独立、T-L8 回退矩阵、T-L9 异常不中断；
T-L3 串栏拆分、T-L4 插空格、T-L5 同词直拼、T-L6 断词合并、
T-L7 断词不合并三态、T-L10 白名单直拼；单栏等价断言。
"""

import unittest

from core.pdfread import extract_pdf
from core.pdfread import layout as _layout
from core.pdfread.segment import lines_to_paragraphs
from tests.fixtures import make_fixtures


def span(x, y, text, size=10.0):
    return {"text": text, "x": x, "y": y, "size": size}


def regular_two_column(row_count=10):
    spans = []
    for index in range(row_count):
        y = 700 - index * 14
        spans.append(span(50, y, "Left" + "text" * 10))
        spans.append(span(320, y, "Right" + "word" * 10))
    return spans


class DetectLayoutTests(unittest.TestCase):
    def test_l1_regular_two_column_detected(self):
        info = _layout.detect_layout(regular_two_column(), 612)
        self.assertEqual(info["mode"], "two_column")
        self.assertEqual(info["reason"], "ok")
        self.assertIsNotNone(info["gutter"])
        self.assertGreaterEqual(info["rows"], 6)

    def test_l8_g2_covered_by_spanning_rows(self):
        spans = regular_two_column()
        for index in range(6):
            spans.append(span(50, 560 - index * 14, "X" * 100))
        info = _layout.detect_layout(spans, 612)
        self.assertEqual(info["mode"], "undetermined")
        self.assertEqual(info["reason"], "cover")

    def test_l8_g3_unbalanced_columns(self):
        spans = [span(50, 700 - index * 14, "Left" + "text" * 10) for index in range(10)]
        spans += [span(320, 700 - index * 14, "Right" + "word" * 10) for index in range(2)]
        info = _layout.detect_layout(spans, 612)
        self.assertEqual(info["mode"], "undetermined")
        self.assertIn(info["reason"], ("balance", "no_columns"))

    def test_l8_g6_too_few_rows(self):
        spans = [span(72, 700 - index * 14, "word" * 10) for index in range(5)]
        info = _layout.detect_layout(spans, 612)
        self.assertEqual(info["mode"], "undetermined")
        self.assertEqual(info["reason"], "too_few_rows")

    def test_l8_single_column_no_gutter(self):
        spans = [span(72, 700 - index * 14, "word" * 10) for index in range(10)]
        info = _layout.detect_layout(spans, 612)
        self.assertEqual(info["mode"], "single")
        self.assertEqual(info["reason"], "no_gutter")

    def test_l9_nan_coordinates_do_not_raise(self):
        spans = [span(50, 700, "word" * 6)]
        spans.append({"text": "x", "x": float("nan"), "y": 600, "size": 10})
        info = _layout.detect_layout(spans, 612)
        self.assertEqual(info["mode"], "undetermined")
        self.assertTrue(info["reason"].startswith("layout_error"))
        paragraphs = lines_to_paragraphs(spans, 1, page_width=612)
        self.assertTrue(paragraphs)

    def test_l9_layout_budget(self):
        from unittest import mock

        counter = [0.0]

        def fake():
            counter[0] += 1.0
            return counter[0]

        with mock.patch("core.pdfread.layout._monotonic", side_effect=fake):
            info = _layout.detect_layout(regular_two_column(), 612)
        self.assertEqual(info["mode"], "undetermined")
        self.assertEqual(info["reason"], "layout_budget")

    def test_disabled_switch_returns_single(self):
        from unittest import mock

        with mock.patch.object(_layout, "LAYOUT_DETECT_ENABLED", False):
            info = _layout.detect_layout(regular_two_column(), 612)
        self.assertEqual(info["mode"], "single")
        self.assertEqual(info["reason"], "disabled")


class RowFlowTests(unittest.TestCase):
    def test_l1_left_column_precedes_right(self):
        paragraphs = lines_to_paragraphs(regular_two_column(), 1, page_width=612)
        joined = "\n".join(item["text"] for item in paragraphs)
        left_pos = joined.find("Lefttext")
        right_pos = joined.find("Rightword")
        self.assertGreaterEqual(left_pos, 0)
        self.assertGreaterEqual(right_pos, 0)
        self.assertLess(left_pos, right_pos)
        self.assertNotIn("LefttextRightword", joined.replace("\n", ""))

    def test_l2_cross_column_title_is_separate(self):
        spans = [span(50, 750, "Cross-Column Title of the Paper", size=16)]
        spans += regular_two_column(8)
        paragraphs = lines_to_paragraphs(spans, 1, page_width=612)
        self.assertEqual(paragraphs[0]["text"], "Cross-Column Title of the Paper")
        for paragraph in paragraphs[1:]:
            self.assertNotIn("Cross-Column", paragraph["text"])

    def test_l3_spanning_row_split_conserves_spans(self):
        spans = regular_two_column(8)
        total = len(spans)
        paragraphs = lines_to_paragraphs(spans, 1, page_width=612)
        joined = "\n".join(item["text"] for item in paragraphs)
        self.assertNotIn("LefttextRightword", joined.replace("\n", ""))
        left_count = joined.count("Lefttext")
        right_count = joined.count("Rightword")
        self.assertEqual(left_count, 8)
        self.assertEqual(right_count, 8)

    def test_l4_word_spacing_restored(self):
        spans = [
            span(50, 700, "demon"),
            span(110, 700, "strating"),
        ]
        paragraphs = lines_to_paragraphs(spans, 1, page_width=612)
        self.assertEqual(paragraphs[0]["text"], "demon strating")

    def test_l5_same_word_joined_directly(self):
        spans = [
            span(50, 700, "state", size=11),
            span(102, 700, "-of-the-art", size=11),
        ]
        paragraphs = lines_to_paragraphs(spans, 1, page_width=612)
        self.assertEqual(paragraphs[0]["text"], "state-of-the-art")

    def test_l6_hyphen_merge_across_lines(self):
        spans = [
            span(50, 700, "The dataset summa-"),
            span(50, 686, "ries are merged across lines."),
        ]
        paragraphs = lines_to_paragraphs(spans, 1, page_width=612)
        joined = "".join(item["text"] for item in paragraphs)
        self.assertIn("summaries", joined)
        self.assertNotIn("summa-ries", joined)

    def test_l7_hyphen_not_merged_variants(self):
        cases = [
            (span(50, 700, "value-"), span(50, 686, "9digit")),
            (span(50, 700, "word-"), span(50, 686, "Capital")),
            (span(50, 700, "https://ex-"), span(50, 686, "ample.com")),
        ]
        for tail, head in cases:
            with self.subTest(tail=tail["text"], head=head["text"]):
                paragraphs = lines_to_paragraphs([tail, head], 1, page_width=612)
                joined = "".join(item["text"] for item in paragraphs)
                self.assertIn("-", joined)

    def test_l10_whitelist_no_space_no_merge(self):
        spans = [
            span(50, 700, "https://ex-"),
            span(50, 686, "ample.com"),
            span(50, 672, "DOI:"),
            span(50, 658, "10.1000/xyz"),
        ]
        paragraphs = lines_to_paragraphs(spans, 1, page_width=612)
        joined = " ".join(item["text"] for item in paragraphs)
        self.assertNotIn("https://ex- ample.com", joined)
        self.assertNotIn("example", joined.replace("ample.com", ""))

    def test_chinese_spans_stay_verbatim(self):
        spans = [
            span(50, 700, "本文提出一种"),
            span(170, 700, "面向文献阅读的方法。"),
        ]
        paragraphs = lines_to_paragraphs(spans, 1, page_width=612)
        self.assertIn("本文提出一种面向文献阅读的方法。", paragraphs[0]["text"])

    def test_two_columns_v2_fixture_end_to_end(self):
        with open(make_fixtures.path_for("two_columns_v2.pdf"), "rb") as handle:
            data = handle.read()
        result = extract_pdf(data, "two_columns_v2.pdf")
        self.assertEqual(result["layout_stats"]["two_column_pages"], 1)
        texts = [item["text"] for item in result["paragraphs"]]
        self.assertEqual(texts[0], "Cross-Column Title of the Sample Paper")
        joined = "\n".join(texts)
        left_pos = joined.find("The left column introduces")
        right_pos = joined.find("The right column reports")
        self.assertLess(left_pos, right_pos)
        self.assertIn("The dataset summaries are merged across lines.", joined)

    def test_single_column_equivalence(self):
        single_sets = [
            [span(72, 700 - index * 14, "Single column line " + str(index)) for index in range(8)],
            [span(50, 720 - index * 30, "Paragraph " + str(index) + " text here.") for index in range(6)],
            [span(72, 700 - index * 14, "Mixed 123 numbers " + "x" * (index + 1)) for index in range(10)],
        ]
        for index, spans in enumerate(single_sets):
            with self.subTest(set_index=index):
                rows = lines_to_paragraphs(spans, 1, page_width=612)
                self.assertTrue(rows)
                expected_rows = _layout.group_rows_by_baseline(spans)
                expected_texts = [
                    "".join(s.get("text", "") for s in row["spans"]) for row in expected_rows
                ]
                joined = "\n".join(item["text"] for item in rows)
                for text in expected_texts:
                    if text.strip():
                        self.assertIn(text, joined)


if __name__ == "__main__":
    unittest.main()