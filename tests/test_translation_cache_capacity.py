"""T158 缓存 LRU 与容量清理专项：两档阈值、主结果不变、清理后降级。"""

import hashlib
import os
import shutil
import tempfile
import unittest
from unittest import mock

from app import card_service, compare_service, qa_service, repo
from core import anchor
from infra.store import backup, paths
from tests.translation_support import (
    BATCH_ID,
    citation_papers,
    english_paragraphs,
    make_batch,
    seed_translation,
    workspace,
    write_service,
)

QUERY = "method"


def _sha_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _sha_tree(directory):
    output = {}
    for root, _dirs, files in os.walk(directory):
        for name in files:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, directory).replace("\\", "/")
            output[rel] = _sha_file(full)
    return output


def _entries(bid):
    output = {}
    for bucket in repo._list_shard_buckets(bid):
        shard = repo.load_translation_shard(bid, bucket)
        output.update(shard.get("entries") or {})
    return output


def _batch(bid, paper_ids=("P1",)):
    papers = []
    for paper_id in paper_ids:
        papers.append(
            {
                "paper_id": paper_id,
                "title": "Paper " + paper_id,
                "paragraphs": english_paragraphs(12),
                "page_count": 2,
            }
        )
    return make_batch(bid, papers)


class BatchLruTests(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        self.batch = _batch(BATCH_ID)

    def tearDown(self):
        self._ws.__exit__(None, None, None)

    def test_batch_limit_evicts_oldest_entries(self):
        sources = [item["text"] for item in english_paragraphs(10)]
        for index, source in enumerate(sources):
            seed_translation(
                BATCH_ID,
                source,
                stamp="2026-11-19T12:00:{:02d}".format(index),
            )
        before = _entries(BATCH_ID)
        self.assertEqual(len(before), 10)

        with mock.patch.object(repo, "TRANSLATION_BATCH_LIMIT_BYTES", 1200):
            result = repo.enforce_translation_cache_limits(BATCH_ID)

        self.assertEqual(result["scope"], "batch")
        self.assertGreater(result["evicted"], 0)
        after = _entries(BATCH_ID)
        self.assertEqual(len(after), 10 - result["evicted"])
        ordered = sorted(
            before.items(), key=lambda pair: pair[1]["last_used_at"]
        )
        dropped = {key for key, _entry in ordered[: result["evicted"]]}
        kept = {key for key, _entry in ordered[result["evicted"]:]}
        self.assertEqual(set(after), kept)
        self.assertFalse(set(after) & dropped)
        stamps = [entry["last_used_at"] for entry in after.values()]
        dropped_stamps = [entry["last_used_at"] for key, entry in before.items() if key in dropped]
        if stamps and dropped_stamps:
            self.assertGreater(min(stamps), max(dropped_stamps))
        index = repo.load_translation_index(BATCH_ID)
        self.assertEqual(index.get("entries"), len(after))
        self.assertLessEqual(
            repo.translation_cache_stats(BATCH_ID)["bytes"],
            max(1200, repo.translation_cache_stats(BATCH_ID)["bytes"]),
        )


class WorkspaceLruTests(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        self.ids = [
            "b_20261119120000_aa01",
            "b_20261119120100_bb01",
            "b_20261119120200_cc01",
        ]
        for position, bid in enumerate(self.ids):
            _batch(bid)
            for index, source in enumerate(english_paragraphs(8)):
                seed_translation(
                    bid,
                    source,
                    stamp="2026-11-19T12:0{}:{:02d}".format(position, index),
                )

    def tearDown(self):
        self._ws.__exit__(None, None, None)

    def test_workspace_limit_purges_oldest_batches(self):
        stats = repo.translation_cache_stats()
        self.assertGreater(stats["bytes"], 2500)

        with mock.patch.object(
            repo, "TRANSLATION_WORKSPACE_LIMIT_BYTES", 2500
        ), mock.patch.object(repo, "TRANSLATION_BATCH_LIMIT_BYTES", 10 ** 7):
            result = repo.enforce_translation_cache_limits()

        self.assertEqual(result["scope"], "workspace")
        purged = result["purged_batches"]
        self.assertGreaterEqual(len(purged), 1)
        self.assertEqual(purged[0], self.ids[0])
        self.assertEqual(purged, sorted(purged))
        self.assertEqual(purged, self.ids[: len(purged)])
        self.assertEqual(_sha_tree(paths.translations_dir(self.ids[0])), {})
        for bid in self.ids[len(purged):]:
            self.assertTrue(_sha_tree(paths.translations_dir(bid)))
        remaining = repo.translation_cache_stats()
        self.assertLessEqual(remaining["bytes"], 2500)
        for bid in purged:
            self.assertEqual(remaining["by_batch"][bid]["entries"], 0)
            self.assertEqual(remaining["by_batch"][bid]["bytes"], 0)
        for bid in self.ids[len(purged):]:
            self.assertGreater(remaining["by_batch"][bid]["entries"], 0)
        self.assertGreater(result["freed_bytes"], 0)


class CleanupIntegrityTests(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        self.batch = make_batch(
            BATCH_ID,
            citation_papers(paper_count=2, paragraphs_per_paper=12),
        )
        write_service(offline=True, translation_enabled=False)
        self.baseline = qa_service.ask(self.batch, QUERY, mode="retrieval")
        self.card_baseline = card_service.generate_card(self.batch, "P1")
        self.table_baseline = compare_service.generate_table(self.batch, ["P1", "P2"])

        texts = [
            item["text"]
            for section in self.card_baseline["sections"]
            for item in section["items"]
            if item.get("kind") == "quote"
        ]
        self.assertTrue(texts)
        for text in texts:
            seed_translation(BATCH_ID, text)
        write_service(offline=True, translation_enabled=True)
        self.card = card_service.generate_card(self.batch, "P1", force_regenerate=True)
        self.table = compare_service.generate_table(self.batch, ["P1", "P2"])

    def tearDown(self):
        self._ws.__exit__(None, None, None)

    def _snapshot(self):
        base = paths.batch_dir(BATCH_ID)
        return {
            "cards": _sha_tree(os.path.join(base, "cards")),
            "tables": _sha_tree(os.path.join(base, "tables")),
            "records": _sha_tree(os.path.join(base, "records")),
            "papers": _sha_tree(os.path.join(base, "papers")),
        }

    def test_purge_keeps_result_files_and_paragraphs(self):
        paragraphs = repo.load_paragraphs(BATCH_ID, "P1")
        cards = repo.list_cards(BATCH_ID)
        before = self._snapshot()
        self.assertTrue(os.path.isdir(paths.translations_dir(BATCH_ID)))

        result = repo.purge_translation_cache(BATCH_ID, confirm=True)

        self.assertGreater(result["entries"], 0)
        self.assertEqual(before, self._snapshot())
        self.assertEqual(repo.load_paragraphs(BATCH_ID, "P1"), paragraphs)
        self.assertEqual(len(repo.list_cards(BATCH_ID)), len(cards))
        self.assertFalse(os.path.isdir(paths.translations_dir(BATCH_ID)))
        self.assertIsNotNone(card_service.get_card(BATCH_ID, "P1"))
        self.assertIsNotNone(compare_service.get_table(BATCH_ID, self.table["table_id"]))

    def test_rerun_after_purge_degrades_to_pending(self):
        citations = [
            {
                "paper_id": item["paper_id"],
                "page": item["page"],
                "para": item["para"],
                "quote": item["quote"],
            }
            for item in self.baseline["citations"]
        ]
        context = repo.build_context(self.batch)
        valid_before, _rejected = anchor.verify_all(citations, context)
        self.assertEqual(len(valid_before), len(citations))
        before_text = [item["text"] for item in self.baseline["points"]]

        repo.purge_translation_cache(BATCH_ID, confirm=True)
        result = qa_service.ask(self.batch, QUERY, mode="retrieval")
        valid_after, _rejected = anchor.verify_all(citations, context)

        self.assertEqual(
            sorted(item["quote"] for item in valid_before),
            sorted(item["quote"] for item in valid_after),
        )
        self.assertEqual([item["text"] for item in result["points"]], before_text)
        self.assertEqual(
            [(item["paper_id"], item["page"], item["para"]) for item in result["citations"]],
            [(item["paper_id"], item["page"], item["para"]) for item in self.baseline["citations"]],
        )
        for citation in result["citations"]:
            self.assertEqual(citation["translation_status"], "pending")
            self.assertIsNone(citation["quote_translation"])
        self.assertEqual(result["translation_summary"]["ok"], 0)
        expected_slots = len(result["points"]) + len({
            (c["paper_id"], c["page"], c["para"]) for c in result["citations"]
        })
        self.assertEqual(result["translation_summary"]["pending"], expected_slots)
        self.assertEqual(result["translation_summary"]["chars"], 0)

        card = card_service.generate_card(self.batch, "P1", force_regenerate=True)
        translated = [
            item["translation"]
            for section in card["sections"]
            for item in section["items"]
            if item.get("translation")
        ]
        self.assertTrue(translated)
        self.assertEqual({item["status"] for item in translated}, {"pending"})
        self.assertTrue(all(item["text"] is None for item in translated))
        self.assertEqual(
            [item["text"] for section in card["sections"] for item in section["items"]],
            [
                item["text"]
                for section in self.card["sections"]
                for item in section["items"]
            ],
        )


class BackupExclusionTests(unittest.TestCase):
    def setUp(self):
        self._ws = workspace()
        self._ws.__enter__()
        self.out = tempfile.mkdtemp(prefix="pr_tr_backup_")
        self.batch = _batch(BATCH_ID)
        for source in [item["text"] for item in english_paragraphs(4)]:
            seed_translation(BATCH_ID, source)

    def tearDown(self):
        self._ws.__exit__(None, None, None)
        shutil.rmtree(self.out, ignore_errors=True)

    def test_backup_excludes_translations_and_imports(self):
        target = os.path.join(self.out, "backup.zip")
        exported = backup.export_zip(target)
        self.assertTrue(os.path.isfile(exported["target"]))
        import zipfile

        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
            self.assertTrue(any(name.endswith("batch.json") for name in names))
            self.assertFalse(
                any("/translations/" in name or name.startswith("translations/") for name in names)
            )

        shutil.rmtree(paths.batch_dir(BATCH_ID))
        result = backup.import_zip(target)
        self.assertTrue(result["imported"])
        self.assertIsNotNone(repo.load_batch(BATCH_ID))
        self.assertFalse(os.path.isdir(paths.translations_dir(BATCH_ID)))
        self.assertTrue(os.path.isdir(paths.batch_dir(BATCH_ID)))


if __name__ == "__main__":
    unittest.main()
