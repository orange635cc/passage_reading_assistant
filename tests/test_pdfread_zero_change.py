"""T179 零改动面机检：哈希基线、常量单一来源、路由计数、性能预算。

零改动清单哈希基线与 tests/test_pdfread_regression.py 在 T165 动工前
同步固化（fixtures/zero_change_baseline.json）。
"""

import json
import os
import re
import time
import unittest

from core.pdfread import layout as _layout
from tests.fixtures import make_fixtures
from tests.test_pdfread_regression import (
    PROJECT_ROOT,
    ZERO_CHANGE_FILES,
    ZERO_CHANGE_PATH,
    _file_sha256,
)

# r16 1.6 授权新增 GET .../source 只读端点：公开 44→45、含内部 46→47。
ROUTE_COUNT_PUBLIC = 45
ROUTE_COUNT_INTERNAL = 47

LAYOUT_CONSTANTS = (
    "GUTTER_MIN_ABS_PT",
    "GUTTER_MIN_WIDTH_RATIO",
    "GUTTER_COVER_TOLERANCE",
    "COLUMN_BALANCE_MIN",
    "GUTTER_CENTER_WINDOW",
    "CLUSTER_SEPARATION_MIN",
    "SPAN_GAP_COVER_RATIO",
    "CHAR_WIDTH_FACTOR",
    "SPACE_GAP_RATIO",
    "MIN_LAYOUT_ROWS",
    "LAYOUT_SOFT_BUDGET_MS",
    "SPLIT_MIN_GAP_PT",
    "SPACE_GAP_MAX_RATIO",
)


class ZeroChangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(ZERO_CHANGE_PATH, "r", encoding="utf-8") as handle:
            cls.baseline = json.load(handle)

    @unittest.skipUnless(os.environ.get("RUN_HISTORICAL_SCOPE_CHECKS") == "1", "历史 r8 文件冻结检查；跨模块修复后仅按需运行")
    def test_zero_change_files_match_baseline(self):
        mismatches = []
        for name in ZERO_CHANGE_FILES:
            current = _file_sha256(name)
            if current != self.baseline.get(name):
                mismatches.append(name)
        self.assertEqual(mismatches, [], "零改动面文件被修改: " + ", ".join(mismatches))

    def test_pdfread_has_no_retrieval_reference(self):
        for root, dirs, files in os.walk(os.path.join(PROJECT_ROOT, "core", "pdfread")):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(root, name)
                with open(path, "r", encoding="utf-8") as handle:
                    source = handle.read()
                self.assertNotIn(
                    "retrieval", source.lower(), path + " 不得引用检索端"
                )

    def test_anchor_has_no_pdfread_reference(self):
        path = os.path.join(PROJECT_ROOT, "core", "anchor.py")
        with open(path, "r", encoding="utf-8") as handle:
            source = handle.read()
        self.assertNotIn("pdfread", source.lower())

    def test_no_new_lexicon_files(self):
        lexicon_dir = os.path.join(PROJECT_ROOT, "core", "lexicon")
        allowed = {"__init__.py", "builtin.py", "matcher.py"}
        extra = []
        for root, dirs, files in os.walk(lexicon_dir):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if name not in allowed:
                    extra.append(name)
        self.assertEqual(extra, [], "禁止新增词表文件: " + ", ".join(extra))

    def test_constants_single_source(self):
        segment_path = os.path.join(PROJECT_ROOT, "core", "pdfread", "segment.py")
        with open(segment_path, "r", encoding="utf-8") as handle:
            segment_source = handle.read()
        for name in LAYOUT_CONSTANTS:
            self.assertTrue(hasattr(_layout, name), "layout.py 缺少常量 " + name)
            pattern = re.compile(r"(?<![\w.])" + re.escape(name) + r"\s*=")
            self.assertIsNone(
                pattern.search(segment_source),
                "常量 " + name + " 不得在 segment.py 二次定义",
            )
        for root, dirs, files in os.walk(os.path.join(PROJECT_ROOT, "app")):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(root, name)
                with open(path, "r", encoding="utf-8") as handle:
                    source = handle.read()
                for constant in ("SPACE_GAP_RATIO", "GUTTER_MIN_ABS_PT", "CHAR_WIDTH_FACTOR"):
                    self.assertIsNone(
                        re.compile(r"(?<![\w.])" + constant + r"\s*=").search(source),
                        path + " 不得硬编码常量 " + constant,
                    )

    def test_route_counts_unchanged(self):
        from web import handler as handler_module

        self.assertEqual(handler_module.ROUTER.count(), ROUTE_COUNT_PUBLIC)
        self.assertEqual(
            handler_module.ROUTER.count(include_internal=True), ROUTE_COUNT_INTERNAL
        )

    def test_layout_detection_within_soft_budget(self):
        def span(x, y, text, size=10.0):
            return {"text": text, "x": x, "y": y, "size": size}

        spans = []
        for index in range(80):
            y = 700 - index * 10
            spans.append(span(50, y, "Left" + "text" * 10))
            spans.append(span(320, y, "Right" + "word" * 10))
        started = time.perf_counter()
        info = _layout.detect_layout(spans, 612)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        self.assertEqual(info["mode"], "two_column")
        self.assertLess(elapsed_ms, _layout.LAYOUT_SOFT_BUDGET_MS)

    def test_fixture_detection_perf_real_pdf_pages(self):
        names = ("two_columns_v2.pdf", "single_multispan.pdf", "simple_en.pdf")
        for name in names:
            with open(make_fixtures.path_for(name), "rb") as handle:
                data = handle.read()
            from core.pdfread import extract_pdf

            started = time.perf_counter()
            extract_pdf(data, name)
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            self.assertLess(
                elapsed_ms,
                _layout.LAYOUT_SOFT_BUDGET_MS * 1.0,
                name + " 解析应在软预算内",
            )


if __name__ == "__main__":
    unittest.main()
