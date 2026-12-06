"""r17 L2：元数据增强与左栏缺失提示的静态约束（零浏览器/零网络）。"""

import hashlib
import json
import os
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(PROJECT_ROOT, "static")


def _read_static(relpath):
    with open(os.path.join(STATIC, relpath), "r", encoding="utf-8") as handle:
        return handle.read()


def _read_project(relpath):
    with open(os.path.join(PROJECT_ROOT, relpath), "r", encoding="utf-8") as handle:
        return handle.read()


def _function_body(text, marker):
    start = text.index(marker)
    end = text.index("\n  };", start) + len("\n  };")
    return text[start:end]


class R17FrontendStaticTests(unittest.TestCase):
    def test_enrich_module_exists_with_switch(self):
        source = _read_project("app/meta_enrich_service.py")
        self.assertIn("META_AI_EXTRACT_ENABLED = True", source)
        self.assertIn("META_HEAD_CHARS", source)
        self.assertIn("META_TAIL_CHARS", source)

    def test_source_sidebar_missing_notice_is_neutral(self):
        js = _read_static("js/source_sidebar.js")
        self.assertIn("该论文未保存原文（历史批次）", js)
        self.assertIn("重新导入该 PDF 后可回看", js)
        self.assertIn("暂无可定位的原文信息，请从结果中的「查看原文」进入", js)
        self.assertNotIn("缺少论文信息，无法打开原文", js)
        body = _function_body(js, "const renderMissingSource")
        for word in ("错误", "故障", "损坏"):
            self.assertNotIn(word, body, "缺失提示不应出现告警措辞: " + word)
        self.assertNotIn("download", body)

    def test_source_pdf_probes_404(self):
        js = _read_static("js/source_pdf.js")
        self.assertIn("HEAD", js)
        self.assertIn("ApiError", js)
        self.assertIn("E_NOT_FOUND", js)

    def test_meta_source_labels_cover_enrich_sources(self):
        js = _read_static("js/views/meta.js")
        for key in ("model", "filename", "homepage", "auto_homepage", "user"):
            self.assertIn(key + ":", js)

    def test_enrich_module_in_all_guard_allowlists(self):
        for name in (
            "test_r13_frontend_static.py",
            "test_r14_frontend_static.py",
            "test_r15_frontend_static.py",
            "test_r16_frontend_static.py",
        ):
            source = _read_project(os.path.join("tests", name))
            self.assertIn('"app/meta_enrich_service.py"', source, name)

    @unittest.skipUnless(os.environ.get("RUN_HISTORICAL_SCOPE_CHECKS") == "1", "历史 r17 元数据文件冻结检查；当前已授权修复该模块")
    def test_meta_service_zero_change_hash(self):
        baseline_path = os.path.join(PROJECT_ROOT, "tests", "fixtures", "zero_change_baseline.json")
        with open(baseline_path, "r", encoding="utf-8") as handle:
            baseline = json.load(handle)
        with open(os.path.join(PROJECT_ROOT, "app", "meta_service.py"), "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        self.assertEqual(digest, baseline["app/meta_service.py"])

    def test_index_html_single_script_no_new_storage(self):
        html = _read_static("index.html")
        self.assertEqual(html.count("<script"), 1)
        self.assertNotIn("localStorage", html)
        self.assertNotIn("sessionStorage", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)


if __name__ == "__main__":
    unittest.main()
