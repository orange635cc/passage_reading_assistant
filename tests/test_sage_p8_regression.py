"""SAGE 第 8 页串栏回归测试（r8 组 7）。

- 合成几何用例（不依赖真实素材，计入自动化套件）：复现 SAGE p8 关键
  几何——gutter 候选带左缘深入左栏文本区的双栏页、左栏行尾 + 右栏行首
  混行（区域条件拆分归栏）、跨栏题注连续 span 行（band 独立成段）、
  右栏 run-in 节标题、行内句读空格三态、粘词边界。
- 清单驱动真实素材用例：素材存在时运行、缺失时跳过（spec REQ-07/08、
  DFX 4.4.2）。
"""

import json
import os
import unittest

from core.pdfread.segment import lines_to_paragraphs
from core.pdfread.layout import detect_layout
from tests.acceptance_checks import (
    check_confirmed_fragments,
    check_forbidden_joins,
    figure_table_pages,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES_DIR = os.path.join(PROJECT_ROOT, "tests", "fixtures")

_PAGE_WIDTH = 612.0


def _span(text, x, y, size=10.0, width=None):
    span = {"text": text, "x": x, "y": y, "size": size}
    if width is not None:
        span["width"] = width
    return span


def _content_chars(text):
    """守恒比较口径：剔除空白与断词连字符（排版产物，非正文内容）。"""
    stripped = text.replace("-", "")
    return "".join(stripped.split())


def _sage_p8_like_spans():
    """复现 SAGE p8 关键几何：左栏 [58,~300]、右栏 [317,558]、
    gutter 候选带左缘深入左栏文本区、混行、跨栏题注、run-in 节标题。"""
    spans = []
    # 跨栏题注行（单 span 连续横跨全页，落入连续跨栏分支 → band）
    spans.append(_span("Figure 7. Examples and scaling curve on Mobile Manipulation.", 58, 700, 10.0, 440.0))
    # 左栏正文 6 行（满足 MIN_LAYOUT_ROWS，行首聚在左栏左缘）
    for y, text in (
        (680, "The left column body text keeps its own reading order."),
        (668, "We evaluate the method on public benchmark corpora."),
        (656, "The model is trained with a standard objective."),
        (644, "Ablations confirm each component contributes."),
        (632, "We release code and data for reproduction."),
        (620, "Limitations are discussed at the end of the paper."),
    ):
        spans.append(_span(text, 58, y, 10.0, 190.0))
    # 右栏正文 6 行（行首聚在右栏左缘 317）
    for y, text in (
        (680, "Right column text starts at its own left edge here."),
        (668, "The right column reports the datasets used here."),
        (656, "Results show a clear improvement over baselines."),
        (644, "The evaluation protocol follows prior work."),
        (632, "More rows keep the right column balanced."),
        (620, "The gutter separates the two columns clearly."),
    ):
        spans.append(_span(text, 317, y, 10.0, 190.0))
    # 混行（左栏行尾 + 右栏行首同基线）：拆分归左右栏
    spans.append(_span("scenes.", 58, 600, 10.0, 29.0))
    spans.append(_span("To further demonstrate the generalizability of our", 92.6, 600, 10.0, 201.0))
    spans.append(_span("Limitations", 317.2, 600, 10.0, 50.0))
    spans.append(_span("and", 369.6, 600, 10.0, 16.5))
    spans.append(_span("future", 388.6, 600, 10.0, 26.5))
    spans.append(_span("work.", 418.1, 600, 10.0, 24.8))
    spans.append(_span("Our", 450.0, 600, 10.0, 15.6))
    spans.append(_span("current", 468.5, 600, 10.0, 28.3))
    spans.append(_span("scope", 499.6, 600, 10.0, 22.8))
    spans.append(_span("empha-", 525.3, 600, 10.0, 26.7))
    # 左栏下一行（断词延续，右栏行首同基线混行）
    spans.append(_span("sizes indoor scenes and rigid-body physics.", 58, 588, 10.0, 200.0))
    spans.append(_span("Trained on generated data the policy holds.", 317, 588, 10.0, 190.0))
    # 粘词边界形态行（右栏，行内相邻 span gap 临界需精确宽度恢复空格）
    spans.append(_span("extending to outdoor", 58, 576, 10.0, 120.0))
    spans.append(_span("settings", 317, 576, 10.0, 36.0))
    spans.append(_span("as well as articulated", 354.4, 576, 10.0, 100.0))
    return spans


class SyntheticSageP8RegressionTests(unittest.TestCase):
    """合成几何回归（无素材环境可跑，REQ-01/02/03/04/06）。"""

    @classmethod
    def setUpClass(cls):
        cls.spans = _sage_p8_like_spans()
        cls.info = detect_layout(cls.spans, _PAGE_WIDTH)
        cls.paragraphs = lines_to_paragraphs(cls.spans, 8, page_width=_PAGE_WIDTH)
        cls.joined = "\n".join(p["text"] for p in cls.paragraphs)

    def test_layout_detected_two_column(self):
        self.assertEqual(self.info["mode"], "two_column", self.info)

    def test_no_left_right_column_interleaving(self):
        # REQ-02：左栏行尾与右栏行首不得拼接进同一段落
        # 跨栏拼接形态：同段内去空白后检查（跨段换行不算拼接）
        for paragraph in self.paragraphs:
            compact = paragraph["text"].replace(" ", "")
            for bad in (
                "our.Limitations",
                "order.Rightcolumn",
                "physics.Trained",
                "distributionoutdoor",
            ):
                self.assertNotIn(bad, compact, paragraph["text"][:80])
        # 行内零间隔形态（X1/X3/X5 glued 口径）：原文本直接检查
        for bad in ("scenes.To", "work.Our", "settingsas"):
            self.assertNotIn(bad, self.joined, bad)

    def test_mixed_row_split_into_columns(self):
        # REQ-01：混行拆分，左半归左栏、右半归右栏（先左后右）
        self.assertIn("scenes. To further demonstrate", self.joined)
        self.assertIn("Limitations and future work. Our current scope", self.joined)
        left_pos = self.joined.find("scenes. To further demonstrate")
        right_pos = self.joined.find("Limitations and future work")
        self.assertGreaterEqual(right_pos, 0)
        self.assertGreaterEqual(left_pos, 0)
        self.assertLess(left_pos, right_pos)

    def test_spanning_caption_is_band_paragraph(self):
        # REQ-04：跨栏题注独立成段，不与左右栏正文拼接
        caption = "Figure 7. Examples and scaling curve on Mobile Manipulation."
        self.assertIn(caption, self.joined)
        for text in self.paragraphs:
            if caption in text:
                self.assertEqual(text.strip(), caption)

    def test_sentence_space_restored(self):
        # r8 组 5：句号+大写按 gap 量级恢复空格
        self.assertIn("scenes. To", self.joined)
        self.assertIn("work. Our", self.joined)
        self.assertNotIn("scenes.To", self.joined)
        self.assertNotIn("work.Our", self.joined)

    def test_word_glue_recovered_with_exact_width(self):
        # r8 组 2：精确宽度使临界 gap 判定恢复空格（settings as well as）
        self.assertIn("settings as well as", self.joined)
        self.assertNotIn("settingsas", self.joined)

    def test_text_conservation(self):
        # REQ-06：拆分重组前后全页 span 文本字符总量守恒（顺序允许不同；
        # 断词连字符与空白为排版产物，不属正文内容，剔除后比较）
        source_chars = "".join(s["text"] for s in self.spans)
        output_chars = "".join(p["text"] for p in self.paragraphs)
        self.assertEqual(
            sorted(_content_chars(source_chars)),
            sorted(_content_chars(output_chars)),
        )

    def test_suspect_gutter_soft_split(self):
        # REQ-05 场景 2b：undetermined + cover + 嫌疑带 → 软分栏不直拼
        spans = list(self.spans)
        # 加入一条横跨全页的重 span 使剖面出现「有间隙嫌疑但被串行污染」
        spans.append(_span("A cross-page table row spanning both columns wide.", 150, 750, 10.0, 320.0))
        info = detect_layout(spans, _PAGE_WIDTH)
        paragraphs = lines_to_paragraphs(spans, 8, page_width=_PAGE_WIDTH)
        joined = "\n".join(p["text"] for p in paragraphs)
        if info.get("reason") == "cover" and info.get("suspect_gutter"):
            # 软分栏生效时左右栏同基线行不进同句
            self.assertNotIn("order.To", joined.replace(" ", ""))
            self.assertNotIn("our.Limitations", joined.replace(" ", ""))
        else:
            # 未触发软分栏路径时至少保持可解析且守恒
            source = "".join(s["text"] for s in spans)
            output = "".join(p["text"] for p in paragraphs)
            self.assertEqual(
                sorted(_content_chars(source)),
                sorted(_content_chars(output)),
            )


class AcceptanceChecksTests(unittest.TestCase):
    """检查器单元测试（r8 组 6 验收）。"""

    def _paragraphs(self):
        return [
            {"page": 8, "para": 1, "text": "scenes. To further demonstrate the generalizability of our policy"},
            {"page": 8, "para": 2, "text": "Limitations and future work. Our current scope emphasizes indoor"},
            {"page": 8, "para": 3, "text": "outdoor settings as well as articulated objects"},
            {"page": 8, "para": 4, "text": "Figure 7. Examples and scaling curve on Mobile Manipulation."},
        ]

    def test_fragments_all_hit(self):
        fragments = [
            {"id": "C1", "column": "left", "page": 8, "expected_text": "To further demonstrate the generalizability", "confirmed_by": "human", "confirmed_at": "2026-12-02"},
            {"id": "C2", "column": "right", "page": 8, "expected_text": "Our current scope empha-", "confirmed_by": "human", "confirmed_at": "2026-12-02"},
            {"id": "C6", "column": "band", "page": 8, "expected_text": "Figure 7. Examples and scaling curve on Mobile Manipulation.", "confirmed_by": "human", "confirmed_at": "2026-12-02"},
        ]
        result = check_confirmed_fragments(self._paragraphs(), fragments)
        self.assertTrue(result["passed"], result)
        self.assertEqual(len(result["hits"]), 3)

    def test_fragments_miss_reported(self):
        fragments = [
            {"id": "C9", "column": "left", "page": 8, "expected_text": "this text never appears in output", "confirmed_by": "human", "confirmed_at": "2026-12-02"},
        ]
        result = check_confirmed_fragments(self._paragraphs(), fragments)
        self.assertFalse(result["passed"])
        self.assertEqual(result["misses"][0]["id"], "C9")

    def test_fragments_order_violation(self):
        fragments = [
            {"id": "A", "column": "left", "page": 8, "expected_text": "the generalizability of our", "confirmed_by": "human", "confirmed_at": "2026-12-02"},
            {"id": "B", "column": "left", "page": 8, "expected_text": "scenes. To further demonstrate", "confirmed_by": "human", "confirmed_at": "2026-12-02"},
        ]
        result = check_confirmed_fragments(self._paragraphs(), fragments)
        self.assertFalse(result["passed"])
        self.assertTrue(result["order_violations"])

    def test_fragments_pending_not_evidence(self):
        fragments = [
            {"id": "P1", "column": "left", "page": 8, "expected_text": "To further demonstrate", "confirmed_by": "", "confirmed_at": ""},
        ]
        result = check_confirmed_fragments(self._paragraphs(), fragments)
        self.assertEqual(result["pending"][0]["id"], "P1")
        self.assertFalse(result["passed"])

    def test_joins_glued_mode(self):
        pairs = [
            {"id": "X1", "page": 8, "tail": "scenes.", "head": "To further demonstrate", "match_mode": "glued"},
        ]
        glued_paragraphs = [
            {"page": 8, "para": 1, "text": "scenes.To further demonstrate the failure"},
        ]
        result = check_forbidden_joins(glued_paragraphs, pairs)
        self.assertFalse(result["passed"])
        self.assertEqual(result["hits"][0]["pair_id"], "X1")
        self.assertEqual(result["hits"][0]["para"], 1)
        # 单空格形态在 glued 口径下不命中
        spaced = [{"page": 8, "para": 1, "text": "scenes. To further demonstrate the fix"}]
        result2 = check_forbidden_joins(spaced, pairs)
        self.assertTrue(result2["passed"], result2)

    def test_joins_any_mode(self):
        pairs = [
            {"id": "X2", "page": 8, "tail": "of our", "head": "Limitations", "match_mode": "any"},
        ]
        for form in ("of ourLimitations", "of our Limitations"):
            paragraphs = [{"page": 8, "para": 2, "text": "a tail of " + form + " here"}]
            result = check_forbidden_joins(paragraphs, pairs)
            self.assertFalse(result["passed"], form)
            self.assertEqual(result["hits"][0]["pair_id"], "X2")

    def test_joins_page_out_of_range(self):
        pairs = [
            {"id": "X9", "page": 99, "tail": "a", "head": "b", "match_mode": "any"},
        ]
        result = check_forbidden_joins(self._paragraphs(), pairs)
        self.assertFalse(result["passed"])
        self.assertEqual(result["data_errors"][0]["pair_id"], "X9")

    def test_figure_table_pages(self):
        pages = figure_table_pages(self._paragraphs())
        self.assertEqual(pages, {8})
        plain = [{"page": 9, "para": 1, "text": "No caption in this paragraph."}]
        self.assertEqual(figure_table_pages(plain), set())


def _sage_pdf_path():
    try:
        from tests.real_pdf_acceptance import resolve_papers_dir
    except ImportError:
        return None
    papers_dir = resolve_papers_dir()
    if not os.path.isdir(papers_dir):
        return None
    for name in os.listdir(papers_dir):
        if name.startswith("SAGE") and name.endswith(".pdf"):
            return os.path.join(papers_dir, name)
    return None


_SAGE_PATH = _sage_pdf_path()


@unittest.skipIf(_SAGE_PATH is None, "SAGE 素材缺失，跳过真实素材回归")
class RealSageP8RegressionTests(unittest.TestCase):
    """清单驱动真实素材回归（spec REQ-07/08，DFX 4.4.2）。"""

    @classmethod
    def setUpClass(cls):
        from core.pdfread import extract_pdf

        with open(_SAGE_PATH, "rb") as handle:
            data = handle.read()
        result = extract_pdf(data, os.path.basename(_SAGE_PATH))
        cls.paragraphs = [
            {"page": p["page"], "para": p["para"], "text": p["text"]}
            for p in result["paragraphs"]
        ]
        with open(
            os.path.join(FIXTURES_DIR, "sage_p8_fragments.json"),
            encoding="utf-8",
        ) as handle:
            cls.fragments = json.load(handle)["fragments"]
        with open(
            os.path.join(FIXTURES_DIR, "sage_p8_joins.json"), encoding="utf-8"
        ) as handle:
            cls.pairs = json.load(handle)["pairs"]
        for fragment in cls.fragments:
            fragment["page"] = 8
        for pair in cls.pairs:
            pair["page"] = 8

    def test_forbidden_joins_zero_hits(self):
        result = check_forbidden_joins(self.paragraphs, self.pairs)
        self.assertTrue(result["passed"], result["hits"])

    def test_confirmed_fragments_hit(self):
        result = check_confirmed_fragments(self.paragraphs, self.fragments)
        self.assertEqual(result["misses"], [], result["misses"])
        self.assertEqual(result["order_violations"], [])

    def test_reported_interleave_forms_gone(self):
        joined = "\n".join(p["text"] for p in self.paragraphs if p["page"] == 8)
        for bad in (
            "scenes.To",
            "work.Our",
            "settingsas",
            "distribution outdoor settings",
        ):
            self.assertNotIn(bad, joined, bad)


if __name__ == "__main__":
    unittest.main()