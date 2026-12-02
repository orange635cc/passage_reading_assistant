"""T152 译文分片缓存：往返、索引、损坏恢复、统计、清理与单写者。"""

import json
import os
import threading
import time
import unittest
from unittest import mock

from app import repo, translate_service
from core.translation import text as ttext
from infra.errors import AppError
from infra.store import atomic, paths
from infra.writer import WRITER
from tests.translation_support import (
    BATCH_ID,
    ENGINE,
    make_batch,
    paragraph,
    reset_runtime,
    seed_translation,
    workspace,
    write_service,
)

SOURCE = "The method reports 92.5% accuracy on the benchmark dataset with 12 layers."


class CacheTestCase(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        make_batch(
            BATCH_ID,
            [
                {
                    "paper_id": "P1",
                    "title": "Paper One",
                    "paragraphs": [paragraph(SOURCE, page=1, para=1)],
                    "page_count": 1,
                }
            ],
        )
        write_service(offline=True, translation_enabled=True)

    def tearDown(self):
        self._ws.__exit__(None, None, None)


class ShardRoundTripTests(CacheTestCase):
    def test_save_and_load(self):
        write_service()
        seed_translation(BATCH_ID, SOURCE, text="该方法在基准数据集上报告了 92.5% 的准确率与 12 层结构。")
        value = ttext.text_hash(SOURCE)
        bucket = ttext.bucket_of(value)
        shard = repo.load_translation_shard(BATCH_ID, bucket)
        self.assertEqual(shard["format_version"], 1)
        entry = shard["entries"][value]
        self.assertEqual(entry["status"], "ok")
        self.assertEqual(entry["engine"], ENGINE)
        self.assertEqual(entry["chars"], len(entry["text"]))
        self.assertIn("92.5%", entry["text"])
        self.assertIn("12", entry["text"])

    def test_bucket_matches_hash_prefix(self):
        seed_translation(BATCH_ID, SOURCE)
        value = ttext.text_hash(SOURCE)
        path = repo.translation_shard_path(BATCH_ID, ttext.bucket_of(value))
        self.assertEqual(os.path.basename(path), value[7:9] + ".json")
        self.assertTrue(os.path.isfile(path))

    def test_no_tmp_residue(self):
        seed_translation(BATCH_ID, SOURCE)
        seed_translation(BATCH_ID, SOURCE + " extra")
        directory = os.path.join(paths.translations_dir(BATCH_ID), "shards")
        leftovers = [name for name in os.listdir(directory) if name.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_cross_batch_isolation(self):
        other = "b_20261119120001_tst2"
        make_batch(
            other,
            [
                {
                    "paper_id": "P1",
                    "title": "Other",
                    "paragraphs": [paragraph(SOURCE)],
                    "page_count": 1,
                }
            ],
        )
        seed_translation(BATCH_ID, SOURCE)
        value = ttext.text_hash(SOURCE)
        other_shard = repo.load_translation_shard(other, ttext.bucket_of(value))
        self.assertEqual(other_shard["entries"], {})
        self.assertNotEqual(
            repo.translation_shard_path(BATCH_ID, ttext.bucket_of(value)),
            repo.translation_shard_path(other, ttext.bucket_of(value)),
        )


class IndexTests(CacheTestCase):
    def test_index_counts_entries_bytes_and_quota(self):
        seed_translation(BATCH_ID, SOURCE)
        index = repo.load_translation_index(BATCH_ID)
        self.assertEqual(index["entries"], 1)
        self.assertGreater(index["bytes"], 0)
        self.assertEqual(index["buckets"], {ttext.bucket_of(ttext.text_hash(SOURCE)): 1})
        self.assertEqual(index["quota"]["max_bytes"], repo.TRANSLATION_BATCH_LIMIT_BYTES)
        self.assertEqual(index["quota"]["used_bytes"], index["bytes"])

    def test_index_missing_falls_back_to_zero(self):
        self.assertFalse(os.path.exists(repo.translation_index_path(BATCH_ID)))
        index = repo.load_translation_index(BATCH_ID)
        self.assertEqual(index["entries"], 0)
        self.assertEqual(index["bytes"], 0)
        self.assertEqual(index["buckets"], {})

    def test_stats_use_shards_when_index_is_missing(self):
        seed_translation(BATCH_ID, SOURCE)
        before = repo.translation_cache_stats(BATCH_ID)
        os.remove(repo.translation_index_path(BATCH_ID))
        after = repo.translation_cache_stats(BATCH_ID)
        self.assertEqual(after["entries"], before["entries"])
        self.assertEqual(after["entries"], 1)
        self.assertEqual(after["bytes"], before["bytes"])

    def test_corrupt_json_is_empty_and_rebuilt(self):
        seed_translation(BATCH_ID, SOURCE)
        value = ttext.text_hash(SOURCE)
        bucket = ttext.bucket_of(value)
        target = repo.translation_shard_path(BATCH_ID, bucket)
        with open(target, "w", encoding="utf-8") as handle:
            handle.write("{not valid json")
        shard = repo.load_translation_shard(BATCH_ID, bucket)
        self.assertEqual(shard["entries"], {})
        seed_translation(BATCH_ID, SOURCE)
        rebuilt = repo.load_translation_shard(BATCH_ID, bucket)
        self.assertEqual(list(rebuilt["entries"]), [value])

    def test_wrong_format_version_treated_as_empty(self):
        value = ttext.text_hash(SOURCE)
        bucket = ttext.bucket_of(value)
        target = repo.translation_shard_path(BATCH_ID, bucket)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as handle:
            json.dump({"format_version": 99, "bucket": bucket, "entries": {value: {}}}, handle)
        self.assertEqual(repo.load_translation_shard(BATCH_ID, bucket)["entries"], {})

    def test_invalid_bucket_forbidden(self):
        for bad in ("zz", "..", "a/b", ""):
            with self.assertRaises(AppError) as ctx:
                repo.load_translation_shard(BATCH_ID, bad)
            self.assertEqual(ctx.exception.code, "E_PATH_FORBIDDEN")
            with self.assertRaises(AppError):
                repo.save_translation_shard(BATCH_ID, bad, {"entries": {}})


class WriteFailureTests(CacheTestCase):
    def test_os_replace_failure_keeps_previous_shard(self):
        seed_translation(BATCH_ID, SOURCE, text="旧译文内容保留 92.5% 与 12。")
        value = ttext.text_hash(SOURCE)
        bucket = ttext.bucket_of(value)
        old = repo.load_translation_shard(BATCH_ID, bucket)["entries"][value]["text"]
        shard = repo.load_translation_shard(BATCH_ID, bucket)
        shard["entries"][value]["text"] = "新的译文不应落盘 92.5% 与 12。"
        with mock.patch.object(atomic.os, "replace", side_effect=OSError("boom")):
            with self.assertRaises(AppError) as ctx:
                repo.save_translation_shard(BATCH_ID, bucket, shard)
        self.assertEqual(ctx.exception.code, "E_WRITE_FAILED")
        current = repo.load_translation_shard(BATCH_ID, bucket)["entries"][value]["text"]
        self.assertEqual(current, old)

    def test_single_writer_serializes_concurrent_writes(self):
        before = WRITER.stats()["done"]
        errors = []

        def worker(index):
            try:
                seed_translation(BATCH_ID, "Concurrent source {num} with 12 layers.".format(num=index),
                                 text="并发译文 {num}，共 12 层。".format(num=index))
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(index,)) for index in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(errors, [])
        stats = WRITER.stats()
        self.assertLessEqual(stats["max_concurrent"], 1)
        self.assertGreaterEqual(stats["done"] - before, 8)
        self.assertEqual(repo.load_translation_index(BATCH_ID)["entries"], 8)


class StatsTests(CacheTestCase):
    def test_counters_and_hit_rate(self):
        reset_runtime()
        repo.note_translation_cache(hit=True)
        repo.note_translation_cache(hit=True)
        repo.note_translation_cache(hit=False)
        repo.note_translation_cache(evicted=2)
        stats = repo.translation_cache_stats()
        self.assertEqual(stats["hits"], 2)
        self.assertEqual(stats["misses"], 1)
        self.assertEqual(stats["hit_rate"], 0.6667)
        self.assertEqual(stats["evicted"], 2)
        self.assertEqual(stats["quota"]["max_bytes"], repo.TRANSLATION_WORKSPACE_LIMIT_BYTES)

    def test_by_batch_and_last_used(self):
        seed_translation(BATCH_ID, SOURCE, stamp="2026-11-19T10:00:00")
        stats = repo.translation_cache_stats()
        self.assertIn(BATCH_ID, stats["by_batch"])
        self.assertEqual(stats["by_batch"][BATCH_ID]["entries"], 1)
        self.assertGreater(stats["by_batch"][BATCH_ID]["bytes"], 0)
        self.assertEqual(stats["last_used_at"], "2026-11-19T10:00:00")

    def test_engine_mismatch_marks_stale(self):
        seed_translation(BATCH_ID, SOURCE, engine="legacy-engine")
        slot = translate_service.make_slot("card", "P1", "method", SOURCE, 0, index=0)
        planned = translate_service.plan("card", [slot], batch_id=BATCH_ID)
        self.assertEqual(planned["hits"]["card:P1:method:0"]["status"], "pending")
        self.assertEqual(planned["summary"]["ok"], 0)
        self.assertEqual(planned["summary"]["pending"], 1)

    def test_engine_match_hits_cache(self):
        seed_translation(BATCH_ID, SOURCE)
        slot = translate_service.make_slot("card", "P1", "method", SOURCE, 0, index=0)
        planned = translate_service.plan("card", [slot], batch_id=BATCH_ID)
        hit = planned["hits"]["card:P1:method:0"]
        self.assertEqual(hit["status"], "ok")
        self.assertEqual(hit["engine"], ENGINE)
        self.assertFalse(hit["truncated"])
        self.assertEqual(planned["summary"]["ok"], 1)
        self.assertGreaterEqual(repo.translation_cache_stats()["hits"], 1)


class PurgeTests(CacheTestCase):
    def test_requires_confirm(self):
        seed_translation(BATCH_ID, SOURCE)
        with self.assertRaises(AppError) as ctx:
            repo.purge_translation_cache(BATCH_ID, confirm=False)
        self.assertEqual(ctx.exception.code, "E_CONFIRM_REQUIRED")
        self.assertTrue(os.path.isdir(paths.translations_dir(BATCH_ID)))

    def test_missing_batch(self):
        with self.assertRaises(AppError) as ctx:
            repo.purge_translation_cache("b_20261119120009_none", confirm=True)
        self.assertEqual(ctx.exception.code, "E_NOT_FOUND")

    def test_removes_directory_and_reports(self):
        seed_translation(BATCH_ID, SOURCE)
        result = repo.purge_translation_cache(BATCH_ID, confirm=True)
        self.assertEqual(result["batch_id"], BATCH_ID)
        self.assertEqual(result["entries"], 1)
        self.assertGreater(result["freed_bytes"], 0)
        self.assertFalse(os.path.isdir(paths.translations_dir(BATCH_ID)))
        self.assertEqual(repo.translation_cache_stats(BATCH_ID)["entries"], 0)


if __name__ == "__main__":
    unittest.main()