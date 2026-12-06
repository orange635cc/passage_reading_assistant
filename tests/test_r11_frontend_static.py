"""r11 L2：前端静态结构断言（tasks 8.2，unittest 风格零依赖）。"""

import os
import re
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(PROJECT_ROOT, "static")


def _read(relpath):
    path = os.path.join(STATIC, relpath)
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def _exists(relpath):
    return os.path.isfile(os.path.join(STATIC, relpath))


class FrontendStructureTests(unittest.TestCase):
    def test_index_html_app_container_and_no_sidebar(self):
        html = _read("index.html")
        self.assertIn('id="app"', html)
        self.assertNotIn("sidebar", html)
        self.assertNotIn("<nav", html)
        self.assertIn('id="global-settings-btn"', html)
        self.assertIn('id="toast-root"', html)
        self.assertIn('id="modal-root"', html)

    def test_main_js_route_functions(self):
        js = _read("js/main.js")
        for token in ("createRoute", "normalizeRoute", "migrateLegacyPrefs", "legacyNavigateTarget"):
            self.assertIn(token, js)
        self.assertIn("PAGES", _read("js/route_core.js"))
        self.assertIn("LEGACY_VIEW_MAP", _read("js/route_core.js"))

    def test_store_js_whitelist_extension(self):
        js = _read("js/store.js")
        self.assertIn('"pr.route"', js)
        self.assertIn('"pr.agentPanel"', js)
        self.assertIn("pr.bs.", js)
        self.assertIn("BATCH_STATE_BUDGET", js)

    def test_layout_css_workspace_grid(self):
        css = _read("css/layout.css")
        for token in (".app-workspace", ".agent-panel", ".is-collapsed", ".drawer-mask", "1024px"):
            self.assertIn(token, css)
        self.assertIn("minmax(0, 1fr)", css)

    def test_components_css_batch_card(self):
        css = _read("css/components.css")
        self.assertIn(".batch-card", css)
        self.assertIn(".ws-tab", css)

    def test_views_no_bus_get_batch_id(self):
        for relpath in ("js/views/qa.js", "js/views/card.js", "js/views/compare.js", "js/views/meta.js"):
            js = _read(relpath)
            self.assertNotIn(
                "bus.getBatchId()",
                js,
                relpath + " 不得读取全局批次（BS-03 代码级断言）",
            )

    def test_legacy_view_files_removed(self):
        for relpath in (
            "js/views/overview.js",
            "js/views/upload.js",
            "js/views/agent.js",
            "js/views/batches.js",
        ):
            self.assertFalse(_exists(relpath), relpath + " 应已删除")

    def test_new_frontend_modules_exist(self):
        for relpath in (
            "js/batch_state.js",
            "js/task_registry.js",
            "js/route_core.js",
            "js/views/home.js",
            "js/views/workspace.js",
            "js/views/papers.js",
            "js/components/agent_panel.js",
        ):
            self.assertTrue(_exists(relpath), relpath + " 应存在")

    def test_new_js_no_credential_keys(self):
        files = [
            "js/batch_state.js",
            "js/task_registry.js",
            "js/route_core.js",
            "js/views/home.js",
            "js/views/workspace.js",
            "js/views/papers.js",
            "js/components/agent_panel.js",
            "js/main.js",
        ]
        # 口径：不得出现凭据赋值/字符串字面量（审计正则自身与导航令牌变量为合法代码）
        value_pattern = re.compile(
            r"=\s*[\"'`][^\"'`]*(?:api[_-]?key|secret|credential)[^\"'`]*[\"'`]",
            re.IGNORECASE,
        )
        key_pattern = re.compile(r"[\"'](api[_-]?key|access[_-]?token|authorization|password)[\"']", re.IGNORECASE)
        for relpath in files:
            js = _read(relpath)
            for line in js.splitlines():
                stripped = line.strip()
                if stripped.startswith(("//", "*", "/*")):
                    continue
                self.assertIsNone(
                    value_pattern.search(stripped),
                    relpath + " 出现疑似凭据赋值: " + stripped,
                )
                self.assertIsNone(
                    key_pattern.search(stripped),
                    relpath + " 出现疑似凭据键名: " + stripped,
                )

    def test_agent_panel_uses_unified_endpoint(self):
        js = _read("js/components/agent_panel.js")
        self.assertIn('"/api/v1/agent"', js)
        self.assertNotIn("/api/v1/agent/v2", js)
        self.assertNotIn("fetch(", js.replace("await post(", ""))

    def test_workspace_panel_outside_main(self):
        js = _read("js/views/workspace.js")
        # 面板容器在主区域外挂载（结构性保证 AP-08）
        self.assertIn("workspace.appendChild(agentHost)", js)
        self.assertIn("createAgentPanel", js)

    def test_tests_js_no_package_json(self):
        self.assertFalse(_exists("../tests_js/package.json"))
        self.assertFalse(_exists("../package.json"))
        self.assertFalse(os.path.isdir(os.path.join(PROJECT_ROOT, "node_modules")))
        for name in os.listdir(os.path.join(PROJECT_ROOT, "tests_js")):
            self.assertTrue(name.endswith(".test.js"), "tests_js 仅含 *.test.js: " + name)


if __name__ == "__main__":
    unittest.main()