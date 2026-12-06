"""T122 术语表验收：内置词表、匹配、持久化、留痕与备份往返。"""

import json
import os
import tempfile
import time
import unittest
import zipfile
from unittest import mock

from app import lexicon_service
from core.lexicon import builtin, matcher
from core.retrieval import tokenize
from infra.errors import AppError
from infra.store import backup, paths

USER_ENTRY = {
    "entry_id": "lx_00000001",
    "zh": "举证责任",
    "en": ["burden of proof"],
    "source": "user",
    "domain": "user",
    "note": "",
}


def reset_cache():
    lexicon_service._CACHE.update({"signature": None, "snapshot": None})


class TempDataDir(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = self.directory.name
        self.previous = paths._DATA_DIR
        paths.set_data_dir(self.root)
        reset_cache()

    def tearDown(self):
        paths._DATA_DIR = self.previous
        reset_cache()
        self.directory.cleanup()

    def config_path(self, name="lexicon.json"):
        return os.path.join(self.root, "config", name)


class BuiltinTableTests(unittest.TestCase):
    def test_size_and_shape(self):
        self.assertLessEqual(len(builtin.BUILTIN_ENTRIES), 2000)
        self.assertGreater(len(builtin.BUILTIN_ENTRIES), 0)
        keys = set()
        for entry in builtin.BUILTIN_ENTRIES:
            self.assertEqual(entry["source"], "builtin")
            self.assertTrue(entry["zh"])
            self.assertTrue(entry["en"])
            self.assertLessEqual(len(entry["zh"]), 40)
            self.assertLessEqual(len(entry["en"]), 8)
            self.assertNotIn(entry["zh"], keys)
            keys.add(entry["zh"])

    def test_covers_legacy_hints(self):
        by_zh = {entry["zh"]: entry for entry in builtin.BUILTIN_ENTRIES}
        for zh_words, en_words in tokenize._BILINGUAL_HINTS:
            for zh in zh_words:
                self.assertIn(zh, by_zh)
                self.assertTrue(set(en_words) <= set(by_zh[zh]["en"]), zh)


class MatcherTests(unittest.TestCase):
    def snapshot(self, entries):
        return {"entries": list(builtin.BUILTIN_ENTRIES) + list(entries)}

    def test_chinese_question_hits_english_side(self):
        found = matcher.match("这些论文的 method 是什么", builtin.builtin_snapshot())
        self.assertTrue(any(item["matched_text"] == "method" for item in found))
        hit = next(item for item in found if item["matched_text"] == "method")
        self.assertEqual(hit["direction"], "en2zh")
        self.assertEqual(hit["zh"], "方法")

    def test_english_question_hits_chinese_side(self):
        found = matcher.match("举证责任如何分配", self.snapshot([USER_ENTRY]))
        hit = next(item for item in found if item["entry_id"] == USER_ENTRY["entry_id"])
        self.assertEqual(hit["direction"], "zh2en")
        self.assertEqual(hit["en"], ["burden of proof"])

    def test_same_entry_only_once(self):
        found = matcher.match("方法 方法 method", builtin.builtin_snapshot())
        ids = [item["entry_id"] for item in found]
        self.assertEqual(len(ids), len(set(ids)))

    def test_empty_question(self):
        self.assertEqual(matcher.match("", builtin.builtin_snapshot()), [])
        self.assertEqual(matcher.match("   ", builtin.builtin_snapshot()), [])

    def test_large_snapshot_within_budget(self):
        entries = [
            {
                "entry_id": "lx_t_{:04d}".format(index),
                "zh": "术语{}".format(index),
                "en": ["term{}".format(index)],
                "source": "user",
            }
            for index in range(4000)
        ]
        snapshot = {"entries": entries}
        started = time.perf_counter()
        found = matcher.match("术语3999 与 term3998 的关系", snapshot)
        elapsed = time.perf_counter() - started
        self.assertTrue(found)
        self.assertLess(elapsed, 0.2)


class LexiconServiceTests(TempDataDir):
    def test_create_increments_version(self):
        result = lexicon_service.create_entry("举证责任", ["burden of proof"])
        self.assertEqual(result["version"], 1)
        self.assertEqual(result["applied"], "next_question")
        items = lexicon_service.list_entries(source="user")
        self.assertEqual(items["total"], 1)
        self.assertEqual(items["items"][0]["entry_id"], "lx_00000000")

    def test_duplicate_zh_merges_english(self):
        first = lexicon_service.create_entry("举证责任", ["burden of proof"])
        second = lexicon_service.create_entry("举证责任", ["onus of proof"])
        self.assertEqual(first["entry_id"], second["entry_id"])
        self.assertEqual(second["version"], 2)
        items = lexicon_service.list_entries(source="user")["items"]
        self.assertEqual(items[0]["en"], ["burden of proof", "onus of proof"])

    def test_invalid_entries_map_to_subcodes(self):
        cases = [
            (("", ["term"]), "LEXICON_EMPTY"),
            (("举证责任", []), "LEXICON_EMPTY"),
            (("举" * 41, ["term"]), "LEXICON_LEN"),
            (("举证责任", ["t{}".format(i) for i in range(9)]), "LEXICON_LEN"),
            (("burden", ["burden of proof"]), "LEXICON_LANG_PAIR"),
            (("举证责任", ["举证责任"]), "LEXICON_LANG_PAIR"),
        ]
        for (zh, en), sub in cases:
            with self.assertRaises(AppError) as caught:
                lexicon_service.create_entry(zh, en)
            self.assertEqual(caught.exception.code, "E_FIELD_INVALID")
            self.assertEqual(caught.exception.detail.get("sub"), sub)

    def test_user_limit(self):
        data = {
            "format_version": 1,
            "version": 1,
            "next_seq": 2000,
            "entries": [
                {
                    "entry_id": "lx_{:08x}".format(index),
                    "zh": "词{}".format(index),
                    "en": ["term{}".format(index)],
                    "source": "user",
                    "domain": "user",
                    "note": "",
                }
                for index in range(2000)
            ],
            "updated_at": None,
        }
        os.makedirs(os.path.dirname(self.config_path()), exist_ok=True)
        with open(self.config_path(), "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
        reset_cache()
        with self.assertRaises(AppError) as caught:
            lexicon_service.create_entry("新词", ["new term"])
        self.assertEqual(caught.exception.code, "E_FIELD_INVALID")
        self.assertEqual(caught.exception.detail.get("sub"), "LEXICON_FULL")

    def test_delete_requires_confirm(self):
        created = lexicon_service.create_entry("举证责任", ["burden of proof"])
        with self.assertRaises(AppError) as caught:
            lexicon_service.delete_entry(created["entry_id"])
        self.assertEqual(caught.exception.code, "E_CONFIRM_REQUIRED")
        result = lexicon_service.delete_entry(created["entry_id"], confirm=True)
        self.assertTrue(result["deleted"])
        self.assertEqual(lexicon_service.list_entries(source="user")["total"], 0)

    def test_builtin_is_read_only(self):
        builtin_id = builtin.BUILTIN_ENTRIES[0]["entry_id"]
        with self.assertRaises(AppError):
            lexicon_service.update_entry(builtin_id, en=["changed"])
        with self.assertRaises(AppError):
            lexicon_service.delete_entry(builtin_id, confirm=True)

    def test_write_failure_keeps_snapshot(self):
        lexicon_service.create_entry("举证责任", ["burden of proof"])
        with mock.patch(
            "infra.store.atomic.os.replace", side_effect=OSError("locked")
        ):
            with self.assertRaises(AppError) as caught:
                lexicon_service.create_entry("注意机制", ["attention"])
        self.assertEqual(caught.exception.code, "E_WRITE_FAILED")
        items = lexicon_service.list_entries(source="user")
        self.assertEqual(items["total"], 1)
        self.assertEqual(items["items"][0]["zh"], "举证责任")

    def test_filter_and_paging(self):
        lexicon_service.create_entry("举证责任", ["burden of proof"])
        lexicon_service.create_entry("注意机制", ["attention"])
        found = lexicon_service.list_entries(source="user", q="attention")
        self.assertEqual(found["total"], 1)
        self.assertEqual(found["items"][0]["zh"], "注意机制")
        page = lexicon_service.list_entries(source="user", limit=1, offset=1)
        self.assertEqual(len(page["items"]), 1)
        self.assertEqual(page["by_source"]["user"], 2)


class ChangeLogTests(TempDataDir):
    def changes(self):
        path = self.config_path("lexicon-changes.jsonl")
        if not os.path.exists(path):
            return []
        with open(path, "r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def test_create_update_delete_are_logged(self):
        created = lexicon_service.create_entry("举证责任", ["burden of proof"])
        lexicon_service.update_entry(created["entry_id"], en=["onus of proof"])
        lexicon_service.delete_entry(created["entry_id"], confirm=True)
        records = self.changes()
        self.assertEqual([item["action"] for item in records], ["create", "update", "delete"])
        self.assertEqual(records[0]["before"], None)
        self.assertEqual(records[1]["before"]["en"], ["burden of proof"])
        self.assertEqual(records[1]["after"]["en"], ["onus of proof"])
        self.assertEqual(records[2]["after"], None)

    def test_trim_keeps_latest(self):
        with mock.patch.object(lexicon_service, "CHANGE_KEEP", 3):
            for index in range(5):
                lexicon_service.create_entry("词{}".format(index), ["term{}".format(index)])
        records = self.changes()
        self.assertEqual(len(records), 3)
        self.assertEqual(records[-1]["after"]["zh"], "词4")

    def test_no_credentials_in_log(self):
        lexicon_service.create_entry("举证责任", ["burden of proof"])
        path = self.config_path("lexicon-changes.jsonl")
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read().lower()
        self.assertNotIn("credential", text)
        self.assertNotIn("authorization", text)


class BackupRoundTripTests(TempDataDir):
    def setUp(self):
        super().setUp()
        self.out = tempfile.TemporaryDirectory()
        self.target = os.path.join(self.out.name, "ws.zip")

    def tearDown(self):
        self.out.cleanup()
        super().tearDown()

    def test_export_includes_lexicon_without_model(self):
        lexicon_service.create_entry("举证责任", ["burden of proof"])
        os.makedirs(os.path.dirname(self.config_path()), exist_ok=True)
        with open(self.config_path("model.json"), "w", encoding="utf-8") as handle:
            json.dump({"credential": "secret"}, handle)
        backup.export_zip(self.target)
        with zipfile.ZipFile(self.target) as archive:
            names = archive.namelist()
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        self.assertIn("config/lexicon.json", names)
        self.assertIn("config/lexicon-changes.jsonl", names)
        self.assertNotIn("config/model.json", names)
        self.assertEqual(manifest["lexicon_version"], 1)

    def test_import_round_trip_bumps_version(self):
        lexicon_service.create_entry("举证责任", ["burden of proof"])
        backup.export_zip(self.target)
        before = lexicon_service.stats()["version"]

        with tempfile.TemporaryDirectory() as fresh:
            paths.set_data_dir(fresh)
            reset_cache()
            imported = backup.import_zip(self.target, strategy="replace")
            self.assertTrue(imported["lexicon_imported"])
            version = lexicon_service.bump_after_import(before)["version"]
            self.assertGreater(version, before)
            items = lexicon_service.list_entries(source="user")
            self.assertEqual(items["total"], 1)
            self.assertEqual(items["items"][0]["zh"], "举证责任")

    def test_missing_lexicon_is_tolerated(self):
        with zipfile.ZipFile(self.target, "w") as archive:
            archive.writestr("manifest.json", json.dumps({"format_version": 1}))
        with tempfile.TemporaryDirectory() as fresh:
            paths.set_data_dir(fresh)
            reset_cache()
            imported = backup.import_zip(self.target, strategy="replace")
            self.assertFalse(imported["lexicon_imported"])
            self.assertEqual(lexicon_service.stats()["total"], len(builtin.BUILTIN_ENTRIES))


if __name__ == "__main__":
    unittest.main()