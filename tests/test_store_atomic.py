"""存储原子性、读修复与路径沙箱测试（T80）。"""

import json
import os
import tempfile
import unittest
from unittest import mock

from infra.errors import AppError
from infra.store import jsonio, paths
from infra.store.atomic import atomic_write_bytes, commit_files

BID = "b_20260101120000_abcd"


class AtomicWriteTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = self.directory.name

    def tearDown(self):
        self.directory.cleanup()

    def target(self, name="a.json"):
        return os.path.join(self.root, "sub", name)

    def assert_no_tmp(self):
        for dir_path, _dirs, files in os.walk(self.root):
            for name in files:
                self.assertFalse(name.endswith(".tmp"), os.path.join(dir_path, name))

    def test_write_and_read_back(self):
        path = atomic_write_bytes(self.target(), b'{"a":1}')
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), b'{"a":1}')
        self.assert_no_tmp()

    def test_replace_failure_keeps_original(self):
        path = atomic_write_bytes(self.target(), b"original")
        with mock.patch("infra.store.atomic.os.replace", side_effect=OSError("locked")):
            with self.assertRaises(AppError) as caught:
                atomic_write_bytes(path, b"new")
        self.assertEqual(caught.exception.code, "E_WRITE_FAILED")
        self.assert_no_tmp()
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), b"original")

    def test_cross_volume_style_failure(self):
        path = atomic_write_bytes(self.target(), b"original")
        with mock.patch(
            "infra.store.atomic.os.replace", side_effect=OSError(18, "cross-device link")
        ):
            with self.assertRaises(AppError) as caught:
                atomic_write_bytes(path, b"new")
        self.assertEqual(caught.exception.code, "E_WRITE_FAILED")
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), b"original")
        self.assert_no_tmp()

    def test_temporary_write_failure(self):
        with mock.patch("infra.store.atomic._write_tmp", side_effect=OSError("disk full")):
            with self.assertRaises(AppError) as caught:
                atomic_write_bytes(self.target(), b"data")
        self.assertEqual(caught.exception.code, "E_WRITE_FAILED")
        self.assert_no_tmp()

    def test_commit_files(self):
        first = self.target("one.json")
        second = self.target("two.json")
        committed = commit_files([(first, b"1"), (second, b"2")])
        self.assertEqual(len(committed), 2)
        with open(first, "rb") as handle:
            self.assertEqual(handle.read(), b"1")
        with open(second, "rb") as handle:
            self.assertEqual(handle.read(), b"2")
        self.assert_no_tmp()

    def test_commit_files_failure_leaves_no_tmp(self):
        first = self.target("one.json")
        second = self.target("two.json")
        calls = {"count": 0}
        real_replace = os.replace

        def flaky(source, target_path):
            calls["count"] += 1
            if calls["count"] >= 2:
                raise OSError("locked")
            return real_replace(source, target_path)

        with mock.patch("infra.store.atomic.os.replace", side_effect=flaky):
            with self.assertRaises(AppError):
                commit_files([(first, b"1"), (second, b"2")])
        self.assert_no_tmp()


class JsonRepairTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = self.directory.name

    def tearDown(self):
        self.directory.cleanup()

    def test_missing_returns_default(self):
        self.assertEqual(jsonio.read_json("missing.json", {"x": 1}, base=self.root), {"x": 1})

    def test_corrupt_json_is_quarantined(self):
        path = os.path.join(self.root, "broken.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        result = jsonio.read_json("broken.json", {"fallback": True}, base=self.root)
        self.assertEqual(result, {"fallback": True})
        self.assertFalse(os.path.exists(path))
        quarantine = os.path.join(self.root, "quarantine")
        self.assertTrue(os.path.isdir(quarantine))
        moved = []
        for dir_path, _dirs, files in os.walk(quarantine):
            moved.extend(os.path.join(dir_path, name) for name in files)
        self.assertEqual(len(moved), 1)
        with open(moved[0], "r", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "{not json")

    def test_write_json_adds_format_version(self):
        path = jsonio.write_json("ok.json", {"a": 1}, base=self.root)
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertEqual(data["format_version"], jsonio.FORMAT_VERSION)
        self.assertEqual(data["a"], 1)

    def test_write_json_refuses_path_traversal(self):
        with self.assertRaises(AppError) as caught:
            jsonio.write_json("../escape.json", {"a": 1}, base=self.root)
        self.assertEqual(caught.exception.code, "E_PATH_FORBIDDEN")


class PathSandboxTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = self.directory.name
        paths.set_data_dir(self.root)

    def tearDown(self):
        self.directory.cleanup()

    def test_resolve_in_accepts_child(self):
        resolved = paths.resolve_in(self.root, "batches/" + BID)
        self.assertTrue(resolved.startswith(os.path.realpath(self.root)))

    def test_resolve_in_rejects_traversal(self):
        for rel in ("../x", "a/../../b", "", None, "C:\\Windows", "/etc/passwd"):
            with self.assertRaises(AppError) as caught:
                paths.resolve_in(self.root, rel)
            self.assertEqual(caught.exception.code, "E_PATH_FORBIDDEN")

    def test_batch_id_validation(self):
        self.assertEqual(paths.check_batch_id(BID), BID)
        for bid in ("../../x", "b_123", "b_20260101120000_abcdef", "", None, "P1"):
            with self.assertRaises(AppError) as caught:
                paths.check_batch_id(bid)
            self.assertEqual(caught.exception.code, "E_PATH_FORBIDDEN")

    def test_paper_id_validation(self):
        self.assertEqual(paths.check_paper_id("P5"), "P5")
        for pid in ("P0", "P6", "../P1", "", None):
            with self.assertRaises(AppError):
                paths.check_paper_id(pid)

    def test_card_and_table_names(self):
        with self.assertRaises(AppError):
            paths.card_path(BID, "../escape")
        with self.assertRaises(AppError):
            paths.table_path(BID, "a/b")
        self.assertTrue(paths.card_path(BID, "c_abc").endswith("c_abc"))

    def test_paths_are_under_data_dir(self):
        self.assertIn(self.root, paths.batch_dir(BID))
        self.assertIn(self.root, paths.paper_dir(BID, "P1"))
        self.assertIn(self.root, paths.record_path(BID, "202601"))


if __name__ == "__main__":
    unittest.main()