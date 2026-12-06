"""r13 L2：前端静态结构断言（tasks 6.4，unittest 风格零依赖）。"""

import os
import re
import shutil
import subprocess
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(PROJECT_ROOT, "static")

# 后端改动授权清单：r15 tasks 6.4 授权的 Agent 两条链，以及 r16 tasks
# 1.3/1.6/3.3/5.2~5.4 授权的后端文件。仅这些路径允许在 git status 中出现，
# 其余 app/core/infra/web/data/config 路径仍受「后端零改动」守护。
_BACKEND_CHANGE_ALLOWLIST = {
    # r15 授权
    "app/agent_service.py",
    "core/agent/intent.py",
    "core/agent/result_ref.py",
    # r16 授权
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


def _read(relpath):
    path = os.path.join(STATIC, relpath)
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def _exists(relpath):
    return os.path.isfile(os.path.join(STATIC, relpath))


def _read_project(relpath):
    path = os.path.join(PROJECT_ROOT, relpath)
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


class R13FrontendStaticTests(unittest.TestCase):
    def test_new_modules_and_tests_exist(self):
        for relpath in ("js/agent_scope.js", "js/agent_suggest.js", "js/panel_prefs.js"):
            self.assertTrue(_exists(relpath), relpath + " 应存在")
        for name in (
            "agent_scope.test.js",
            "agent_suggest.test.js",
            "panel_prefs.test.js",
        ):
            self.assertTrue(
                os.path.isfile(os.path.join(PROJECT_ROOT, "tests_js", name)),
                "tests_js/" + name + " 应存在",
            )

    def test_new_modules_are_offline_and_pure(self):
        for relpath in ("js/agent_scope.js", "js/agent_suggest.js", "js/panel_prefs.js"):
            js = _read(relpath)
            self.assertNotIn("fetch(", js, relpath + " 不得联网")
            self.assertNotIn("XMLHttpRequest", js, relpath + " 不得联网")
            self.assertNotIn("localStorage", js, relpath + " 不得写存储")
            self.assertNotIn("api.js", js, relpath + " 不得依赖接口层")
        self.assertNotIn("setItem", _read("js/agent_suggest.js"), "推荐不得持久化")

    def test_agent_panel_endpoints_and_payload_fields(self):
        js = _read("js/components/agent_panel.js")
        endpoints = set(re.findall(r'"/api/v1/([a-z_]+)', js))
        self.assertTrue(endpoints.issubset({"agent", "traces"}), "出现新增端点: " + str(endpoints))
        self.assertIn('"/api/v1/agent"', js)
        self.assertNotIn("/api/v1/agent/v2", js)
        self.assertIn("batch_id", js)
        self.assertIn('trigger_source: "natural_language"', js)
        self.assertIn("paper_ids", js)

    def test_workspace_endpoints_unchanged(self):
        js = _read("js/views/workspace.js")
        endpoints = set(re.findall(r'"/api/v1/([a-z_]+)', js))
        self.assertTrue(endpoints.issubset({"batches", "tasks"}), "出现新增端点: " + str(endpoints))
        self.assertIn("workspace.appendChild(agentHost)", js)

    def test_store_whitelist_not_extended(self):
        js = _read("js/store.js")
        self.assertEqual(js.count('"pr.agentPanel"'), 1, "pref 键不得重复/新增")
        self.assertEqual(js.count("const BATCH_KEY_PREFIX"), 1)
        self.assertNotIn("pr.agentPanel.mode", js)
        self.assertNotIn("pr.agentPanel.floatingPosition", js)

    def test_no_credential_keys_in_js(self):
        files = [
            "js/agent_scope.js",
            "js/agent_suggest.js",
            "js/panel_prefs.js",
            "js/batch_state.js",
            "js/components/agent_panel.js",
            "js/views/workspace.js",
            "js/main.js",
        ]
        value_pattern = re.compile(
            r"=\s*[\"'`][^\"'`]*(?:api[_-]?key|secret|credential)[^\"'`]*[\"'`]",
            re.IGNORECASE,
        )
        key_pattern = re.compile(
            r"[\"'](api[_-]?key|access[_-]?token|authorization|password|secret)[\"']",
            re.IGNORECASE,
        )
        for relpath in files:
            js = _read(relpath)
            for line in js.splitlines():
                stripped = line.strip()
                if stripped.startswith(("//", "*", "/*")):
                    continue
                self.assertIsNone(value_pattern.search(stripped), relpath + " 疑似凭据赋值: " + stripped)
                self.assertIsNone(key_pattern.search(stripped), relpath + " 疑似凭据键名: " + stripped)

    def test_index_html_has_single_module_script(self):
        html = _read("index.html")
        self.assertEqual(html.count("<script"), 1, "不得新增 script 标签")
        self.assertIn('type="module"', html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)

    def test_aria_semantics_present(self):
        panel = _read("js/components/agent_panel.js")
        for token in (
            "aria-expanded",
            "aria-controls",
            "aria-haspopup",
            "aria-checked",
            "aria-disabled",
            "aria-live",
            "aria-selected",
            'role: "checkbox"',
            'role: "listbox"',
            'role: "option"',
            "tabindex",
        ):
            self.assertIn(token, panel, "agent_panel.js 缺少 " + token)

        workspace = _read("js/views/workspace.js")
        for token in (
            'role: "dialog"',
            "aria-label",
            "aria-expanded",
            "aria-controls",
            'aria-pressed',
        ):
            self.assertIn(token, workspace, "workspace.js 缺少 " + token)
        self.assertNotIn("aria-modal", workspace, "悬浮窗必须为非模态（不得 aria-modal）")

    def test_css_dual_mode_and_a11y(self):
        layout = _read("css/layout.css")
        for token in (".agent-fab", ".agent-float", "is-floating", "prefers-reduced-motion"):
            self.assertIn(token, layout, "layout.css 缺少 " + token)
        self.assertIn("z-index: 45", layout)

        components = _read("css/components.css")
        for token in (".agent-scope-item", ".agent-suggests", ".suggest-chip", ":focus-visible"):
            self.assertIn(token, components, "components.css 缺少 " + token)

    @unittest.skipUnless(os.environ.get("RUN_HISTORICAL_SCOPE_CHECKS") == "1", "历史 r13 前端专属改动范围检查；当前已授权后端修复")
    def test_backend_files_untouched(self):
        git = shutil.which("git")
        if not git:
            self.skipTest("git 不可用，跳过后端零改动 git 状态断言")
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
                self.assertFalse(path.startswith(prefix), "后端路径出现改动: " + path)


if __name__ == "__main__":
    unittest.main()
