"""启动自愈与记录修复测试（T81）。"""

import json
import os
import tempfile
import unittest

from infra.store import jsonl, paths, recover as recover_module
from infra.store.recover import recover

BID = "b_20260101120000_abcd"


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = self.directory.name
        self.batch = os.path.join(self.root, "batches", BID)
        self.paper = os.path.join(self.batch, "papers", "P1")
        os.makedirs(self.paper, exist_ok=True)

    def tearDown(self):
        self.directory.cleanup()

    def write(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        mode = "wb" if isinstance(data, bytes) else "w"
        kwargs = {} if isinstance(data, bytes) else {"encoding": "utf-8"}
        with open(path, mode, **kwargs) as handle:
            handle.write(data)

    def test_cleans_tmp_and_staging(self):
        self.write(os.path.join(self.paper, "card.json.1234.tmp"), b"partial")
        staging = os.path.join(self.batch, ".staging")
        os.makedirs(staging, exist_ok=True)
        self.write(os.path.join(staging, "x.json"), b"{}")
        recover(self.root)
        self.assertFalse(os.path.exists(os.path.join(self.paper, "card.json.1234.tmp")))
        self.assertFalse(os.path.exists(staging))

    def test_restores_bak_without_target(self):
        bak = os.path.join(self.paper, "batch.json.bak")
        self.write(bak, b'{"restored":true}')
        recover(self.root)
        target = os.path.join(self.paper, "batch.json")
        self.assertTrue(os.path.exists(target))
        self.assertFalse(os.path.exists(bak))
        with open(target, "rb") as handle:
            self.assertEqual(handle.read(), b'{"restored":true}')

    def test_removes_stale_bak_when_target_exists(self):
        target = os.path.join(self.paper, "batch.json")
        bak = target + ".bak"
        self.write(target, b'{"current":true}')
        self.write(bak, b'{"stale":true}')
        recover(self.root)
        self.assertTrue(os.path.exists(target))
        self.assertFalse(os.path.exists(bak))
        with open(target, "rb") as handle:
            self.assertEqual(handle.read(), b'{"current":true}')

    def test_marks_parsing_as_interrupted(self):
        progress = os.path.join(self.paper, "progress.json")
        self.write(progress, json.dumps({"status": "parsing", "page_done": 2}))
        recover(self.root)
        with open(progress, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertEqual(data["status"], "interrupted")
        self.assertIn("note", data)

    def test_leaves_other_statuses_untouched(self):
        progress = os.path.join(self.paper, "progress.json")
        self.write(progress, json.dumps({"status": "done"}))
        recover(self.root)
        with open(progress, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertEqual(data["status"], "done")
        self.assertNotIn("note", data)

    def test_repairs_jsonl_half_line(self):
        records = os.path.join(self.batch, "records", "202601.jsonl")
        good = json.dumps({"id": 1}, ensure_ascii=False)
        self.write(records, good + "\n" + '{"id": 2}\n{"broken":')
        recover(self.root)
        with open(records, "r", encoding="utf-8") as handle:
            content = handle.read()
        self.assertEqual(content, good + "\n" + '{"id": 2}\n')
        with open(records, "r", encoding="utf-8") as handle:
            items = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(len(items), 2)

    def test_complete_records_are_preserved(self):
        records = os.path.join(self.batch, "records", "202601.jsonl")
        lines = [json.dumps({"id": index}, ensure_ascii=False) for index in range(5)]
        self.write(records, "\n".join(lines) + "\n")
        recover(self.root)
        self.assertEqual(jsonl.read_all(records), [{"id": index} for index in range(5)])

    def test_recovery_is_idempotent(self):
        self.write(os.path.join(self.paper, "card.json.abc.tmp"), b"x")
        progress = os.path.join(self.paper, "progress.json")
        self.write(progress, json.dumps({"status": "parsing"}))
        records = os.path.join(self.batch, "records", "202601.jsonl")
        self.write(records, '{"id":1}\n{"broken":')
        recover(self.root)
        first = {}
        for dir_path, _dirs, files in os.walk(self.root):
            for name in files:
                path = os.path.join(dir_path, name)
                with open(path, "rb") as handle:
                    first[path] = handle.read()
        recover(self.root)
        second = {}
        for dir_path, _dirs, files in os.walk(self.root):
            for name in files:
                path = os.path.join(dir_path, name)
                with open(path, "rb") as handle:
                    second[path] = handle.read()
        self.assertEqual(first, second)
        with open(progress, "r", encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["status"], "interrupted")

    def test_sets_data_dir(self):
        recover(self.root)
        self.assertEqual(os.path.abspath(paths.data_dir()), os.path.abspath(self.root))

    def test_repair_tail_returns_false_for_clean_file(self):
        records = os.path.join(self.batch, "records", "202601.jsonl")
        self.write(records, '{"id":1}\n')
        self.assertFalse(jsonl.repair_tail(records))
        self.assertFalse(jsonl.repair_tail(os.path.join(self.batch, "missing.jsonl")))

    def test_module_is_callable(self):
        self.assertTrue(callable(recover_module.recover))


if __name__ == "__main__":
    unittest.main()