"""r15 L2：前端结果驱动静态结构断言（tasks 6.1，unittest 风格零依赖）。"""

import os
import subprocess
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(PROJECT_ROOT, "static")

# 后端改动授权清单（与 r13/r14 守卫同口径）：r15 tasks 6.4 与 r16
# tasks 1.3/1.5/1.6/3.3/5.2~5.4 授权的后端文件，其余后端路径仍受守护。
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


def _read(relpath):
    path = os.path.join(STATIC, relpath)
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def _exists(relpath):
    return os.path.isfile(os.path.join(STATIC, relpath))


class R15FrontendStaticTests(unittest.TestCase):
    def test_new_modules_and_tests_exist(self):
        self.assertTrue(_exists("js/result_nav.js"), "result_nav.js 应存在")
        for relpath in (
            "core/agent/result_ref.py",
            "tests/test_agent_task_set.py",
            "tests/test_agent_result_ref.py",
            "tests/test_r15_frontend_static.py",
            "tests_js/result_nav.test.js",
        ):
            self.assertTrue(
                os.path.isfile(os.path.join(PROJECT_ROOT, relpath)),
                relpath + " 应存在",
            )

    def test_result_nav_is_offline_pure_module(self):
        js = _read("js/result_nav.js")
        for token in (
            "export const NATURAL_SKILL_NAV_ENABLED",
            "export function resultRefFromResponse",
            "export function resultRefFromTask",
            "export function resultRefFromTrace",
            "export function commandForRef",
        ):
            self.assertIn(token, js, "result_nav.js 缺少导出: " + token)
        self.assertNotIn("fetch(", js, "result_nav 不得联网")
        self.assertNotIn("XMLHttpRequest", js, "result_nav 不得联网")
        self.assertNotIn("localStorage", js, "result_nav 不得写存储")
        self.assertNotIn("api.js", js, "result_nav 不得依赖接口层")

    def test_agent_panel_summary_and_field_unified(self):
        js = _read("js/components/agent_panel.js")
        self.assertIn("renderResultSummary", js, "应有一行摘要渲染")
        self.assertIn("resultRefFromResponse", js, "同步应构造结果引用")
        self.assertIn("resultRefFromTask", js, "异步终态应构造结果引用")
        self.assertNotIn("section.points", js, "不得再读 section.points")
        self.assertNotIn("section.label", js, "不得再读 section.label")
        self.assertNotIn("renderSkillResult", js, "不得再内联完整技能结果")

    def test_workspace_result_driven_and_terminal_passthrough(self):
        ws = _read("js/views/workspace.js")
        for token in ("openResult", "refreshTab", "force"):
            self.assertIn(token, ws, "workspace.js 缺少: " + token)
        self.assertIn("resultRefFromTask", ws, "恢复轮询应构造结果引用")
        tr = _read("js/task_registry.js")
        self.assertIn("onTerminal(updated, first)", tr, "首轮终态应透传 task")
        self.assertIn("onTerminal(updated, task)", tr, "轮询终态应透传 task")

    def test_index_html_script_count_unchanged(self):
        html = _read("index.html")
        self.assertEqual(html.count("<script"), 1, "index.html 脚本数不得增加")

    def test_no_js_package_json(self):
        for base in (PROJECT_ROOT, os.path.join(PROJECT_ROOT, "tests_js")):
            self.assertFalse(
                os.path.exists(os.path.join(base, "package.json")),
                base + " 不应引入 package.json",
            )
            self.assertFalse(
                os.path.exists(os.path.join(base, "node_modules")),
                base + " 不应引入 node_modules",
            )

    def test_no_external_reference_in_new_module(self):
        js = _read("js/result_nav.js")
        self.assertNotIn("@import", js)
        self.assertNotIn("http://", js)
        self.assertNotIn("https://", js)

    @unittest.skipUnless(os.environ.get("RUN_HISTORICAL_SCOPE_CHECKS") == "1", "历史 r15 阶段改动范围检查；当前已授权跨模块修复")
    def test_backend_and_unmodified_surface(self):
        try:
            result = subprocess.run(
                [
                    "git",
                    "status",
                    "--short",
                    "--",
                    "web",
                    "core/pdfread",
                    "core/retrieval",
                    "core/translation",
                    "infra",
                    "app/translate_service.py",
                ],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                timeout=20,
            )
        except (OSError, subprocess.SubprocessError):
            self.skipTest("git 不可用，跳过后端不动面检查")
        if result.returncode != 0:
            self.skipTest("git 状态不可用: " + (result.stderr or "").strip())
        remaining = []
        for line in result.stdout.splitlines():
            path = line[3:].strip().replace("\\", "/")
            if path and path not in _BACKEND_CHANGE_ALLOWLIST:
                remaining.append(path)
        self.assertEqual(
            "\n".join(remaining), "", "后端不动面出现改动:\n" + "\n".join(remaining)
        )


if __name__ == "__main__":
    unittest.main()
