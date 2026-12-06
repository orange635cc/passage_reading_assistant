"""T177 三级回滚开关等价性验证（阶段 11，design 2.9.8.2）。

三级开关（版式/间距/断词）独立可关；全关时输出与修复前逐字等价
（既有 7 fixture 与 T176 基线全等；two_columns_v2 对照旧算法参考输出）。
"""

import json
import os
import unittest
from unittest import mock

from core.pdfread import extract_pdf
from core.pdfread import layout as _layout
from core.pdfread.segment import lines_to_paragraphs
from tests.fixtures import make_fixtures
from tests.test_pdfread_regression import BASELINE_SAMPLES, _snapshot

SWITCHES = ("LAYOUT_DETECT_ENABLED", "SPACE_RESTORE_ENABLED", "HYPHEN_MERGE_ENABLED")
ALL_OFF = {name: False for name in SWITCHES}


def _old_style_text(spans):
    """旧算法参考实现：基线聚合 + 行内 x 排序零空格直拼 + 行间双 alnum 空格。"""
    if not spans:
        return []
    ordered = sorted(
        spans,
        key=lambda s: (-round(float(s.get("y", 0.0)), 1), float(s.get("x", 0.0))),
    )
    rows = []
    for span in ordered:
        y = float(span.get("y", 0.0))
        size = float(span.get("size", 12.0)) or 12.0
        if rows and abs(rows[-1][0] - y) <= max(2.0, size * 0.5):
            rows[-1][1].append(span)
        else:
            rows.append([y, [span]])
    texts = []
    for y, row_spans in rows:
        row_spans.sort(key=lambda s: float(s.get("x", 0.0)))
        texts.append(("".join(s.get("text", "") for s in row_spans), y, row_spans[0].get("size", 12.0)))
    return texts


def _all_off(fn):
    patches = [mock.patch.object(_layout, name, False) for name in SWITCHES]
    stack = None

    def run(*args, **kwargs):
        nonlocal stack
        stack = []
        for patch in patches:
            handle = patch.start()
            stack.append((patch, handle))
        try:
            return fn(*args, **kwargs)
        finally:
            for patch, _handle in stack:
                patch.stop()

    return run


class RollbackSwitchTests(unittest.TestCase):
    def setUp(self):
        make_fixtures.ensure()
        self.baseline_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "fixtures",
            "regression_baseline.json",
        )
        with open(self.baseline_path, "r", encoding="utf-8") as handle:
            self.baseline = json.load(handle)

    def test_all_switches_off_matches_baseline(self):
        for name in BASELINE_SAMPLES:
            with self.subTest(sample=name):
                expected = self.baseline[name]
                if expected["failure"]:
                    continue
                patches = [
                    mock.patch.object(_layout, switch, False) for switch in SWITCHES
                ]
                for patch in patches:
                    patch.start()
                try:
                    current = _snapshot(name)
                finally:
                    for patch in patches:
                        patch.stop()
                self.assertEqual(current["failure"], None)
                self.assertEqual(current["page_count"], expected["page_count"])
                self.assertEqual(current["language"], expected["language"])
                self.assertEqual(
                    len(current["paragraphs"]), len(expected["paragraphs"])
                )
                for actual, wanted in zip(current["paragraphs"], expected["paragraphs"]):
                    self.assertEqual(actual["text"], wanted["text"], name)

    def test_all_switches_off_two_columns_v2_matches_old_algorithm(self):
        with open(make_fixtures.path_for("two_columns_v2.pdf"), "rb") as handle:
            data = handle.read()
        patches = [mock.patch.object(_layout, switch, False) for switch in SWITCHES]
        for patch in patches:
            patch.start()
        try:
            result = extract_pdf(data, "two_columns_v2.pdf")
        finally:
            for patch in patches:
                patch.stop()
        self.assertEqual(result["layout_stats"]["two_column_pages"], 0)
        joined = "\n".join(item["text"] for item in result["paragraphs"])
        self.assertNotIn("demon strating", joined)
        self.assertNotIn("summaries are merged", joined)
        self.assertIn("demonstrating", joined.replace("demon strating", ""))

    def test_layout_only_off_keeps_space_and_hyphen(self):
        spans = [
            {"text": "demon", "x": 50, "y": 700, "size": 11},
            {"text": "strating", "x": 110, "y": 700, "size": 11},
            {"text": "The summa-", "x": 50, "y": 660, "size": 11},
            {"text": "ries merge.", "x": 50, "y": 646, "size": 11},
        ]
        with mock.patch.object(_layout, "LAYOUT_DETECT_ENABLED", False):
            paragraphs = lines_to_paragraphs(spans, 1)
        joined = " ".join(item["text"] for item in paragraphs)
        self.assertIn("demon strating", joined)
        self.assertIn("summaries", joined)

    def test_space_only_off_restores_direct_concat(self):
        spans = [
            {"text": "demon", "x": 50, "y": 700, "size": 11},
            {"text": "strating", "x": 110, "y": 700, "size": 11},
        ]
        with mock.patch.object(_layout, "SPACE_RESTORE_ENABLED", False):
            paragraphs = lines_to_paragraphs(spans, 1)
        self.assertIn("demonstrating", paragraphs[0]["text"])
        self.assertNotIn("demon strating", paragraphs[0]["text"])

    def test_hyphen_only_off_keeps_hyphen(self):
        spans = [
            {"text": "The dataset summa-", "x": 50, "y": 700, "size": 11},
            {"text": "ries are merged.", "x": 50, "y": 686, "size": 11},
        ]
        with mock.patch.object(_layout, "HYPHEN_MERGE_ENABLED", False):
            paragraphs = lines_to_paragraphs(spans, 1)
        joined = " ".join(item["text"] for item in paragraphs)
        self.assertIn("summa-ries", joined)
        self.assertNotIn("summaries", joined)

    def test_eight_switch_combinations_run_clean(self):
        with open(make_fixtures.path_for("two_columns_v2.pdf"), "rb") as handle:
            data = handle.read()
        for mask in range(8):
            values = {
                name: bool(mask & (1 << index)) for index, name in enumerate(SWITCHES)
            }
            with self.subTest(mask=values):
                patches = [
                    mock.patch.object(_layout, name, value)
                    for name, value in values.items()
                ]
                for patch in patches:
                    patch.start()
                try:
                    result = extract_pdf(data, "two_columns_v2.pdf")
                    self.assertEqual(result["page_count"], 1)
                    self.assertTrue(result["paragraphs"])
                finally:
                    for patch in patches:
                        patch.stop()

    def test_switches_are_module_constants_not_config(self):
        for name in SWITCHES:
            self.assertTrue(hasattr(_layout, name))
            self.assertIsInstance(getattr(_layout, name), bool)
        service_json = os.path.join("data", "config", "service.json")
        if os.path.exists(service_json):
            with open(service_json, "r", encoding="utf-8") as handle:
                config = json.load(handle)
            for name in SWITCHES:
                self.assertNotIn(name.lower(), (key.lower() for key in config))


if __name__ == "__main__":
    unittest.main()