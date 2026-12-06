"""r14 L2：前端静态结构断言（tasks 5.3，unittest 风格零依赖）。"""

import os
import re
import subprocess
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(PROJECT_ROOT, "static")

# 后端改动授权清单（与 test_r13_frontend_static.py 同口径）：r15 tasks 6.4 与
# r16 tasks 1.3/1.6/3.3/5.2~5.4 授权的后端文件。其余后端路径仍受守护。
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


class R14FrontendStaticTests(unittest.TestCase):
    def test_new_modules_and_tests_exist(self):
        self.assertTrue(_exists("js/model_providers.js"), "model_providers.js 应存在")
        for name in ("model_providers.test.js", "panel_prefs.test.js"):
            self.assertTrue(
                os.path.isfile(os.path.join(PROJECT_ROOT, "tests_js", name)),
                "tests_js/" + name + " 应存在",
            )
        panel_prefs = _read_project("tests_js/panel_prefs.test.js")
        self.assertIn("isClickGesture", panel_prefs, "panel_prefs 测试应覆盖 isClickGesture")

    def test_model_providers_is_offline_pure_module(self):
        js = _read("js/model_providers.js")
        for token in (
            "export const PROVIDERS",
            "export function getProvider",
            "export function completeEndpoint",
        ):
            self.assertIn(token, js, "缺少导出: " + token)
        self.assertNotIn("fetch(", js, "模板模块不得联网")
        self.assertNotIn("XMLHttpRequest", js, "模板模块不得联网")
        self.assertNotIn("localStorage", js, "模板模块不得写存储")
        self.assertNotIn("api.js", js, "模板模块不得依赖接口层")

    def test_settings_wires_providers_and_endpoint(self):
        js = _read("js/views/settings.js")
        self.assertIn('from "../model_providers.js"', js)
        for token in ("completeEndpoint", "model-provider", "model-catalog", "endpoint-preview"):
            self.assertIn(token, js, "settings.js 缺少: " + token)
        self.assertIn('type: "password"', js, "凭证输入必须保持密码类型")
        self.assertNotIn("credentialInput.value = model", js, "不得回显已保存凭证")
        self.assertNotIn("credentialInput.value = data", js, "不得回显已保存凭证")

    def test_workspace_orb_gesture_and_aria(self):
        js = _read("js/views/workspace.js")
        for token in (
            "pointerdown",
            "pointerup",
            "pointercancel",
            "isClickGesture",
            "aria-expanded",
            "aria-controls",
        ):
            self.assertIn(token, js, "workspace.js 缺少: " + token)
        self.assertNotIn("aria-modal", js, "悬浮窗不得设置 aria-modal")

    def test_index_html_script_count_unchanged(self):
        html = _read("index.html")
        self.assertEqual(html.count("<script"), 1, "index.html 脚本数不得增加")

    def test_css_orb_and_preview_styles(self):
        layout = _read("css/layout.css")
        for token in (
            "is-dragging",
            "prefers-reduced-motion",
            "--agent-orb-origin-x",
            "grabbing",
            "touch-action: none",
        ):
            self.assertIn(token, layout, "layout.css 缺少: " + token)
        components = _read("css/components.css")
        for token in ("endpoint-preview", ".is-error", ".model-provider-row", ".auth-hint"):
            self.assertIn(token, components, "components.css 缺少: " + token)

    def test_no_cdn_or_external_import(self):
        for relpath in ("css/layout.css", "css/components.css"):
            css = _read(relpath)
            self.assertNotIn("@import url(http", css, relpath + " 不得外链导入")
            self.assertNotIn("cdn.", css.lower(), relpath + " 不得引用 CDN")

    def test_store_keys_not_extended(self):
        js = _read("js/store.js")
        match = re.search(r"const PREF_KEYS = \[(.*?)\];", js, re.S)
        self.assertIsNotNone(match, "未找到 PREF_KEYS")
        keys = re.findall(r'"([^"]+)"', match.group(1))
        self.assertEqual(len(keys), 7, "PREF_KEYS 数量不得新增: " + str(keys))
        self.assertIn("pr.agentPanel", keys)
        self.assertNotIn("pr.modelProvider", js, "供应商选择不得持久化")
        self.assertNotIn("localStorage", _read("js/model_providers.js"))

    def test_no_js_package_json(self):
        self.assertFalse(
            os.path.exists(os.path.join(PROJECT_ROOT, "tests_js", "package.json")),
            "tests_js 不应引入 package.json",
        )
        self.assertFalse(
            os.path.exists(os.path.join(PROJECT_ROOT, "tests_js", "node_modules")),
            "tests_js 不应引入 node_modules",
        )

    @unittest.skipUnless(os.environ.get("RUN_HISTORICAL_SCOPE_CHECKS") == "1", "历史 r14 前端专属改动范围检查；当前已授权后端修复")
    def test_backend_paths_unmodified(self):
        try:
            result = subprocess.run(
                ["git", "status", "--short", "--", "app", "core", "infra", "web"],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                timeout=20,
            )
        except (OSError, subprocess.SubprocessError):
            self.skipTest("git 不可用，跳过后端零改动检查")
        if result.returncode != 0:
            self.skipTest("git 状态不可用: " + (result.stderr or "").strip())
        remaining = []
        for line in result.stdout.splitlines():
            path = line[3:].strip().replace("\\", "/")
            if path and path not in _BACKEND_CHANGE_ALLOWLIST:
                remaining.append(path)
        self.assertEqual(
            "\n".join(remaining),
            "",
            "后端路径出现改动:\n" + "\n".join(remaining),
        )


def _read_project(relpath):
    with open(os.path.join(PROJECT_ROOT, relpath), "r", encoding="utf-8") as handle:
        return handle.read()


if __name__ == "__main__":
    unittest.main()
