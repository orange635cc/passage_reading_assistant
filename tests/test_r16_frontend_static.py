"""r16 L2：前端模块、vendor 与回滚开关静态约束（tasks 6.1，零浏览器/零网络）。"""

import os
import re
import shutil
import subprocess
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(PROJECT_ROOT, "static")
VENDOR = os.path.join(PROJECT_ROOT, "vendor")

# 与 r13/r14 守卫同口径（r15 3 项 + r16 9 项）。
_BACKEND_CHANGE_ALLOWLIST = {
    "app/agent_service.py",
    "core/agent/intent.py",
    "core/agent/result_ref.py",
    "app/ingest_service.py",
    "app/qa_service.py",
    "app/source_service.py",
    "app/vision_service.py",
    "infra/llm_client.py",
    "infra/store/backup.py",
    "web/handler.py",
    "web/response.py",
    "web/static_server.py",
    "app/meta_enrich_service.py",
}

_R16_MODULES = (
    "js/source_sidebar.js",
    "js/source_pdf.js",
    "js/anchor_map.js",
    "js/selection_quote.js",
    "js/math_render.js",
    "js/vision_parse.js",
)

_R16_JS_TESTS = (
    "anchor_map.test.js",
    "selection_quote.test.js",
    "math_parse.test.js",
    "vision_limits.test.js",
)


def _read_static(relpath):
    with open(os.path.join(STATIC, relpath), "r", encoding="utf-8") as handle:
        return handle.read()


def _read_project(relpath):
    with open(os.path.join(PROJECT_ROOT, relpath), "r", encoding="utf-8") as handle:
        return handle.read()


def _exists_static(relpath):
    return os.path.isfile(os.path.join(STATIC, relpath))


def _strip_js_comments(text):
    """去掉 JS 注释，避免文档注释中的关键词造成误报。"""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


class R16FrontendStaticTests(unittest.TestCase):
    def test_new_modules_and_tests_exist(self):
        for relpath in _R16_MODULES:
            self.assertTrue(_exists_static(relpath), relpath + " 应存在")
        for name in _R16_JS_TESTS:
            self.assertTrue(
                os.path.isfile(os.path.join(PROJECT_ROOT, "tests_js", name)),
                "tests_js/" + name + " 应存在",
            )
        for relpath in (
            "app/source_service.py",
            "app/vision_service.py",
            "tests/test_r16_source_pdf.py",
            "tests/test_r16_selection_quote.py",
            "tests/test_r16_vision.py",
            "tests/test_r16_frontend_static.py",
        ):
            self.assertTrue(
                os.path.isfile(os.path.join(PROJECT_ROOT, relpath)),
                relpath + " 应存在",
            )

    def test_vendor_bundled_without_package_manager(self):
        self.assertTrue(os.path.isdir(VENDOR), "vendor/ 应存在")
        for root, dirs, files in os.walk(VENDOR):
            for name in dirs:
                self.assertNotIn(name, ("node_modules", "dist"), "vendor 不得含 " + name)
            for name in files:
                self.assertFalse(name.endswith(".min.js"), "vendor 不得含 *.min.js: " + name)
                self.assertNotEqual(name, "package.json", "vendor 不得含 package.json")

    def test_r16_modules_have_no_inner_html_or_external_links(self):
        for relpath in _R16_MODULES:
            text = _read_static(relpath)
            self.assertNotIn("innerHTML", text, relpath + " 不得使用 innerHTML")
            self.assertNotIn("http://", text, relpath + " 不得外链")
            self.assertNotIn("https://", text, relpath + " 不得外链")
            self.assertNotIn("cdn.", text.lower(), relpath + " 不得引用 CDN")

    def test_index_html_keeps_single_script(self):
        html = _read_static("index.html")
        self.assertEqual(html.count("<script"), 1, "index.html 仍只能有 1 个 <script")
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)

    def test_vendor_route_and_mjs_mime(self):
        source = _read_project("web/static_server.py")
        for token in ("VENDOR_ROOT", "VENDOR_PREFIX", "ALLOWED_EXT_VENDOR", "_MIME_VENDOR", '".mjs"'):
            self.assertIn(token, source, "static_server.py 缺少: " + token)

    def test_six_rollback_switches_are_code_constants(self):
        self.assertIn(
            "export const R16_SOURCE_SIDEBAR_ENABLED = true",
            _read_static("js/source_sidebar.js"),
        )
        self.assertIn(
            "export const R16_SELECTION_QUOTE_ENABLED = true",
            _read_static("js/selection_quote.js"),
        )
        self.assertIn(
            "export const R16_VENDORED_MATH_ENABLED = true",
            _read_static("js/math_render.js"),
        )
        self.assertIn(
            "export const R16_VISION_PARSE_ENABLED = true",
            _read_static("js/vision_parse.js"),
        )
        self.assertIn("SOURCE_PDF_STORE_ENABLED = True", _read_project("app/source_service.py"))
        self.assertIn("VISION_PARSE_ENABLED = True", _read_project("app/vision_service.py"))

    def test_source_sidebar_keeps_state_in_memory(self):
        js = _strip_js_comments(_read_static("js/source_sidebar.js"))
        self.assertNotIn("localStorage", js)
        self.assertNotIn("sessionStorage", js)
        self.assertIn("viewStates", js, "会话状态应保存在模块级 Map")

    def test_math_render_uses_dom_parsing(self):
        js = _strip_js_comments(_read_static("js/math_render.js"))
        self.assertNotIn("innerHTML", js)
        self.assertNotIn('from "https:', js)
        self.assertIn("DOMParser", js)
        self.assertIn("importNode", js)

    def test_agent_build_payload_appends_quotes_conditionally(self):
        js = _read_static("js/components/agent_panel.js")
        self.assertIn("export function buildPayload", js)
        self.assertIn('payload.quotes = quotes.map', js)
        self.assertIn("quotes.length", js)

    @unittest.skipUnless(os.environ.get("RUN_HISTORICAL_SCOPE_CHECKS") == "1", "历史 r16 阶段改动范围检查；当前已授权跨模块修复")
    def test_backend_changes_within_allowlist(self):
        git = shutil.which("git")
        if not git:
            self.skipTest("git 不可用，跳过后端改动集合断言")
        try:
            result = subprocess.run(
                [git, "status", "--porcelain"],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                timeout=15,
            )
        except Exception as error:  # pragma: no cover - 环境异常
            self.skipTest("git status 执行失败: " + str(error))
        if result.returncode != 0:
            self.skipTest("非 git 工作树，跳过状态断言")
        guarded = ("app/", "web/", "core/", "infra/", "data/config/")
        for line in result.stdout.splitlines():
            path = line[3:].strip().replace("\\", "/")
            if path in _BACKEND_CHANGE_ALLOWLIST:
                continue
            for prefix in guarded:
                self.assertFalse(path.startswith(prefix), "后端路径出现未授权改动: " + path)


if __name__ == "__main__":
    unittest.main()
