"""T176 逐字一致回归基线：既有 7 个 fixture 的 extract_pdf 输出黄金快照。

基线生成于 segment.py 动工之前（阶段 11 执行顺序约束：先基线后动工）。
基线黄金文件生成后只读：任何实现改动导致不匹配都判回归，
禁止「重新生成基线以通过测试」（除非走需求变更流程）。
"""

import hashlib
import json
import os
import unittest

from core.pdfread import extract_pdf, PdfError
from tests.fixtures import make_fixtures

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures")
BASELINE_PATH = os.path.join(FIXTURES, "regression_baseline.json")
ZERO_CHANGE_PATH = os.path.join(FIXTURES, "zero_change_baseline.json")

BASELINE_SAMPLES = (
    "simple_en.pdf",
    "chinese_cmap.pdf",
    "two_columns.pdf",
    "no_text_layer.pdf",
    "corrupt_xref.pdf",
    "broken_structure.pdf",
    "encrypted.pdf",
)

ZERO_CHANGE_FILES = (
    "core/lang.py",
    "core/anchor.py",
    "core/columns.py",
    "core/naming.py",
    "core/quotecheck.py",
    "core/retrieval/__init__.py",
    "core/retrieval/tokenize.py",
    "core/retrieval/rank.py",
    "core/retrieval/excerpt.py",
    "core/retrieval/thresholds.py",
    "core/retrieval/index.py",
    "core/lexicon/__init__.py",
    "core/translation/__init__.py",
    "core/translation/text.py",
    "core/translation/quota.py",
    "core/translation/prompt.py",
    "core/translation/parse.py",
    "app/qa_service.py",
    "app/card_service.py",
    "app/compare_service.py",
    "app/meta_service.py",
    "app/translate_service.py",
    "app/repo.py",
    "infra/store/__init__.py",
    "infra/store/paths.py",
    "infra/store/atomic.py",
    "infra/store/jsonio.py",
    "infra/store/jsonl.py",
    "infra/store/recover.py",
    "infra/store/backup.py",
    "infra/store/quota.py",
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read_fixture(name):
    with open(make_fixtures.path_for(name), "rb") as handle:
        return handle.read()


def _snapshot(sample):
    data = _read_fixture(sample)
    try:
        result = extract_pdf(data, sample)
    except PdfError as exc:
        return {"failure": exc.code}
    return {
        "page_count": result["page_count"],
        "language": result["language"],
        "printable_ratio": result["printable_ratio"],
        "per_page": result["per_page"],
        "paragraphs": [
            {
                "page": paragraph["page"],
                "para": paragraph["para"],
                "text": paragraph["text"],
                "row_range": paragraph.get("row_range"),
                "section_hint": paragraph.get("section_hint", ""),
                "lang": paragraph.get("lang"),
            }
            for paragraph in result["paragraphs"]
        ],
        "failure": None,
    }


def _file_sha256(relative):
    path = os.path.join(PROJECT_ROOT, relative)
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def generate_baseline():
    baseline = {name: _snapshot(name) for name in BASELINE_SAMPLES}
    with open(BASELINE_PATH, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(baseline, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    return baseline


def generate_zero_change_baseline():
    baseline = {name: _file_sha256(name) for name in ZERO_CHANGE_FILES}
    with open(ZERO_CHANGE_PATH, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(baseline, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    return baseline


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "generate":
        result = generate_baseline()
        generate_zero_change_baseline()
        print("baseline samples:", sorted(result))
        sys.exit(0)
    unittest.main()


class RegressionBaselineTests(unittest.TestCase):
    """T-S1/T-S2/T-S3：单栏英文、中文直拼不变、7 fixture 全集逐字一致。"""

    @classmethod
    def setUpClass(cls):
        make_fixtures.ensure()
        with open(BASELINE_PATH, "r", encoding="utf-8") as handle:
            cls.baseline = json.load(handle)

    def test_baseline_covers_all_samples(self):
        self.assertEqual(sorted(self.baseline), sorted(BASELINE_SAMPLES))

    def test_output_matches_baseline_verbatim(self):
        for name in BASELINE_SAMPLES:
            with self.subTest(sample=name):
                current = _snapshot(name)
                expected = self.baseline[name]
                self.assertEqual(
                    current["failure"], expected["failure"], name + " failure mismatch"
                )
                if expected["failure"]:
                    continue
                self.assertEqual(current["page_count"], expected["page_count"], name)
                self.assertEqual(current["language"], expected["language"], name)
                self.assertEqual(current["printable_ratio"], expected["printable_ratio"], name)
                self.assertEqual(current["per_page"], expected["per_page"], name)
                self.assertEqual(
                    len(current["paragraphs"]), len(expected["paragraphs"]), name
                )
                for actual, wanted in zip(current["paragraphs"], expected["paragraphs"]):
                    self.assertEqual(actual["page"], wanted["page"], name)
                    self.assertEqual(actual["para"], wanted["para"], name)
                    if actual["text"] != wanted["text"]:
                        position = 0
                        while (
                            position < min(len(actual["text"]), len(wanted["text"]))
                            and actual["text"][position] == wanted["text"][position]
                        ):
                            position += 1
                        self.fail(
                            "{}: text mismatch at offset {}:\n  actual: {!r}\n  expect: {!r}".format(
                                name,
                                position,
                                actual["text"][position : position + 40],
                                wanted["text"][position : position + 40],
                            )
                        )
                    self.assertEqual(actual["lang"], wanted["lang"], name)
                    self.assertEqual(actual["row_range"], wanted["row_range"], name)
                    self.assertEqual(actual["section_hint"], wanted["section_hint"], name)

    def test_chinese_joined_without_spaces(self):
        current = _snapshot("chinese_cmap.pdf")
        joined = "".join(item["text"] for item in current["paragraphs"])
        self.assertIn("本文提出一种面向文献阅读的检索方法。", joined)
        self.assertIn("实验在中文语料上进行，结果显示检索命中率明显提升。", joined)