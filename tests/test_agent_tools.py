"""Agent 工具注册表单元测试（r9 组⑦·7.2）。"""

import os
import tempfile
import unittest

import app.agent_tools as agent_tools
import tests.translation_support as support
from app import batch_service
from infra.errors import AppError
from infra.store import init_workspace, paths


class AgentToolsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="agent_tools_ut_")
        paths._DATA_DIR = cls.tmp
        support.reset_runtime()
        init_workspace(cls.tmp)
        support.write_service(offline=True)
        cls.batch = batch_service.create_batch("工具单测批次")
        cls.bid = cls.batch["batch_id"]

    @classmethod
    def tearDownClass(cls):
        support.reset_runtime()
        paths._TRACES_DIR = None

    def test_registry_structure(self):
        tools = agent_tools.list_tools()
        self.assertEqual(len(tools), 1)
        spec = tools[0]
        self.assertEqual(spec["name"], "metadata_query")
        for key in ("description", "input_schema", "output_schema", "error_codes"):
            self.assertIn(key, spec)

    def test_metadata_query_normal(self):
        result, call = agent_tools.dispatch_tool("metadata_query", self.bid, {})
        self.assertIn("items", result)
        self.assertIn("total", result)
        self.assertEqual(call["tool"], "metadata_query")
        self.assertIsNone(call["error"])
        self.assertGreaterEqual(call["elapsed_ms"], 0)

    def test_metadata_query_filters_combined(self):
        result, call = agent_tools.dispatch_tool(
            "metadata_query", self.bid, {"author": "Shen", "year": "2024"}
        )
        self.assertEqual(result["total"], 0)
        self.assertEqual(call["result_count"], 0)

    def test_invalid_year_rejected(self):
        with self.assertRaises(AppError) as ctx:
            agent_tools.dispatch_tool("metadata_query", self.bid, {"year": "abcd"})
        self.assertEqual(ctx.exception.code, "E_FIELD_INVALID")

    def test_batch_not_found(self):
        with self.assertRaises(AppError) as ctx:
            agent_tools.dispatch_tool(
                "metadata_query", "b_20260101000000_abcd", {}
            )
        self.assertEqual(ctx.exception.code, "E_NOT_FOUND")

    def test_unregistered_tool_rejected(self):
        with self.assertRaises(AppError) as ctx:
            agent_tools.dispatch_tool("no_such_tool", self.bid, {})
        self.assertEqual(ctx.exception.code, "E_FIELD_INVALID")
        self.assertIn("未注册", ctx.exception.detail)

    def test_empty_result_is_not_error(self):
        result, _ = agent_tools.dispatch_tool(
            "metadata_query", self.bid, {"q": "不存在的关键词"}
        )
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["items"], [])

    def test_handler_no_network_imports(self):
        import ast

        source_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "app",
            "agent_tools.py",
        )
        with open(source_path, "r", encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        forbidden = {"socket", "urllib", "urllib.request", "requests", "http.client"}
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module or "")
        for name in imported:
            self.assertNotIn(name, forbidden, "禁止的网络 import: " + name)


if __name__ == "__main__":
    unittest.main()