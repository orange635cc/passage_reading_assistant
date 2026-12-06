"""T161 零依赖机检与锚点覆盖：标准库边界、译文层 IO 隔离、前端无外链。"""

import ast
import os
import re
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".codeartsdoer",
    ".tmp_chrome",
    ".tmp_run",
    ".tmp_tools",
    "data",
}
BANNED_MANIFESTS = (
    "requirements.txt",
    "package.json",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "pyproject.toml",
    "setup.py",
    "Pipfile",
    "Pipfile.lock",
)
BANNED_DIRS = ("node_modules", "dist")
TRANSLATION_IO_MODULES = ("os", "io", "urllib", "socket", "http", "requests", "pathlib")
EXTERNAL_PATTERNS = (
    re.compile(r"<script[^>]+src\s*=\s*[\"']https?:", re.IGNORECASE),
    re.compile(r"<link[^>]+href\s*=\s*[\"']https?:", re.IGNORECASE),
    re.compile(r"@import\s+url\(\s*[\"']?https?:", re.IGNORECASE),
    re.compile(r"\bfrom\s+[\"']https?:", re.IGNORECASE),
    re.compile(r"\bfetch\(\s*[\"']https?:", re.IGNORECASE),
)
ANCHOR_MODULES = {
    "引用定位可回溯": ("test_anchor.py", "test_translation_quote_immutable.py"),
    "超域声明": ("test_qa_records_compat.py", "test_api_contract.py"),
    "幂等": ("test_api_contract.py",),
    "原子写": ("test_store_atomic.py", "test_recovery.py"),
    "无原文持久化": ("test_pdfread.py", "test_api_contract.py"),
    "监听范围": ("test_api_contract.py",),
    "路径穿越": ("test_api_contract.py",),
    "凭证不外泄": ("test_api_contract.py",),
    "零第三方依赖": ("test_zero_deps.py",),
    "卡片落盘后可见": ("test_api_contract.py",),
    "quote 不可变": ("test_translation_quote_immutable.py",),
    "引用条数不减少": ("test_translation_citation_parity.py",),
    "离线零外发": ("test_translation_offline.py",),
    "配额截断按序": ("test_translation_quota_truncation.py",),
}


def _walk(directory, suffixes):
    for dirpath, dirnames, filenames in os.walk(directory):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        for name in filenames:
            if name.endswith(suffixes):
                yield os.path.join(dirpath, name)


def _local_names():
    names = set()
    for entry in os.listdir(PROJECT_ROOT):
        path = os.path.join(PROJECT_ROOT, entry)
        if entry.endswith(".py"):
            names.add(entry[:-3])
        elif os.path.isdir(path) and os.path.isfile(os.path.join(path, "__init__.py")):
            names.add(entry)
    return names


def _imported_roots(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                yield node.module.split(".")[0]


class DependencyManifestTests(unittest.TestCase):
    def test_no_dependency_manifests(self):
        for name in BANNED_MANIFESTS:
            self.assertFalse(
                os.path.exists(os.path.join(PROJECT_ROOT, name)),
                "禁止依赖清单文件: " + name,
            )

    def test_no_bundled_directories_or_minified_assets(self):
        for dirpath, dirnames, filenames in os.walk(PROJECT_ROOT):
            dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
            for name in dirnames:
                self.assertNotIn(name, BANNED_DIRS, "禁止目录: " + os.path.join(dirpath, name))
            for name in filenames:
                self.assertFalse(
                    name.endswith(".min.js"),
                    "禁止压缩产物: " + os.path.join(dirpath, name),
                )


class BackendImportTests(unittest.TestCase):
    def test_backend_imports_are_stdlib_or_local(self):
        stdlib = set(getattr(sys, "stdlib_module_names", ()))
        local = _local_names()
        failures = []
        for path in _walk(PROJECT_ROOT, (".py",)):
            with open(path, "r", encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), filename=path)
            for name in _imported_roots(tree):
                if name in stdlib or name in local:
                    continue
                failures.append("{}: {}".format(os.path.relpath(path, PROJECT_ROOT), name))
        self.assertEqual(failures, [], "非标准库或非本仓库导入: " + ", ".join(failures))

    def test_translation_core_has_no_io(self):
        directory = os.path.join(PROJECT_ROOT, "core", "translation")
        failures = []
        for path in sorted(_walk(directory, (".py",))):
            with open(path, "r", encoding="utf-8") as handle:
                source = handle.read()
            tree = ast.parse(source, filename=path)
            for name in _imported_roots(tree):
                if name in TRANSLATION_IO_MODULES:
                    failures.append("{}: import {}".format(os.path.basename(path), name))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    if node.func.id in ("open", "exec", "eval"):
                        failures.append(
                            "{}: {}()".format(os.path.basename(path), node.func.id)
                        )
        self.assertEqual(failures, [], "译文核心层不得进行 IO: " + ", ".join(failures))

    def test_pdfread_layout_is_pure(self):
        path = os.path.join(PROJECT_ROOT, "core", "pdfread", "layout.py")
        with open(path, "r", encoding="utf-8") as handle:
            tree = ast.parse(handle.read(), filename=path)
        stdlib = set(getattr(sys, "stdlib_module_names", ()))
        local = _local_names()
        io_modules = ("open", "os", "io", "urllib", "socket", "pathlib", "requests")
        for name in _imported_roots(tree):
            self.assertIn(name, stdlib | local, "layout.py 只允许标准库导入: " + name)
            self.assertNotIn(name, io_modules, "layout.py 禁止 IO 模块: " + name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotIn(node.func.id, ("open", "exec", "eval"))


class FrontendDependencyTests(unittest.TestCase):
    def test_frontend_has_no_inner_html(self):
        failures = []
        for path in _walk(os.path.join(PROJECT_ROOT, "static"), (".js", ".html")):
            with open(path, "r", encoding="utf-8") as handle:
                if "innerHTML" in handle.read():
                    failures.append(os.path.relpath(path, PROJECT_ROOT))
        self.assertEqual(failures, [], "前端禁止 innerHTML 拼接: " + ", ".join(failures))

    def test_frontend_has_no_external_resources(self):
        failures = []
        for path in _walk(os.path.join(PROJECT_ROOT, "static"), (".js", ".css", ".html")):
            with open(path, "r", encoding="utf-8") as handle:
                source = handle.read()
            for pattern in EXTERNAL_PATTERNS:
                if pattern.search(source):
                    failures.append(os.path.relpath(path, PROJECT_ROOT))
                    break
        self.assertEqual(failures, [], "前端禁止外链资源: " + ", ".join(failures))


class AnchorCoverageTests(unittest.TestCase):
    def test_anchor_modules_exist(self):
        missing = []
        for anchor, modules in ANCHOR_MODULES.items():
            for module in modules:
                path = os.path.join(PROJECT_ROOT, "tests", module)
                if not os.path.isfile(path):
                    missing.append("{} -> {}".format(anchor, module))
        self.assertEqual(missing, [], "锚点缺少覆盖用例: " + ", ".join(missing))

    def test_increment_anchor_assertions(self):
        expectations = {
            "test_translation_quote_immutable.py": ("verified", "quote"),
            "test_translation_citation_parity.py": ("citations", "quota_exceeded"),
            "test_translation_offline.py": ("translate_call.call_count, 0",),
            "test_translation_quota_truncation.py": ("quota_hit", "task_calls"),
        }
        for module, tokens in expectations.items():
            path = os.path.join(PROJECT_ROOT, "tests", module)
            with open(path, "r", encoding="utf-8") as handle:
                source = handle.read()
            for token in tokens:
                self.assertIn(token, source, "{} 缺少断言标记 {}".format(module, token))


if __name__ == "__main__":
    unittest.main()