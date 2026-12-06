"""T84 并发正确性：单写者队列保证批内多篇并发解析不丢更新。"""

import os
import shutil
import tempfile
import threading
import time
import unittest

from app import batch_service, ingest_service, repo, tasks
from infra.store import init_workspace, paths
from infra.writer import WRITER
from tests.fixtures.make_fixtures import _HELVETICA, _build_pdf, _stream

STATE = {}


def _build_paged_pdf(page_count, tag):
    objects = {1: b"<< /Type /Catalog /Pages 2 0 R >>", 3: _HELVETICA}
    kids = []
    number = 4
    for index in range(page_count):
        text = "{} page {} holds one paragraph of readable content.".format(tag, index + 1)
        objects[number] = _stream(
            "BT /F1 12 Tf 72 720 Td ({}) Tj ET".format(text).encode("latin-1")
        )
        page_number = number + 1
        objects[page_number] = (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents "
            + str(number).encode()
            + b" 0 R >>"
        )
        kids.append(str(page_number).encode() + b" 0 R")
        number += 2
    objects[2] = (
        b"<< /Type /Pages /Kids ["
        + b" ".join(kids)
        + b"] /Count "
        + str(page_count).encode()
        + b" >>"
    )
    return _build_pdf(objects)


def setUpModule():
    STATE["old_dir"] = paths._DATA_DIR
    STATE["tmp"] = tempfile.mkdtemp(prefix="passage_concurrency_")
    init_workspace(STATE["tmp"])


def tearDownModule():
    paths._DATA_DIR = STATE.get("old_dir")
    shutil.rmtree(STATE.get("tmp", ""), ignore_errors=True)


class ConcurrentIngestTests(unittest.TestCase):
    def test_five_concurrent_parses_all_become_readable(self):
        batch = batch_service.create_batch("并发解析验证")
        batch_id = batch["batch_id"]
        task_ids = []
        for index in range(1, 6):
            data = _build_paged_pdf(index, "conc{}".format(index))
            result = ingest_service.ingest_async(
                batch_id, data, "conc-{}.pdf".format(index)
            )
            self.assertFalse(result["duplicated"])
            task_ids.append(result["task_id"])

        records = []
        deadline = time.time() + 120
        while time.time() < deadline:
            records = [tasks.get_task(task_id) for task_id in task_ids]
            if all(
                item and item["status"] in ("completed", "failed") for item in records
            ):
                break
            time.sleep(0.05)

        self.assertEqual(
            [item["status"] if item else None for item in records],
            ["completed"] * 5,
            [item["error"] if item else None for item in records],
        )

        latest = repo.load_batch(batch_id)
        papers = {paper["paper_id"]: paper for paper in latest.get("papers", [])}
        self.assertEqual(sorted(papers), ["P1", "P2", "P3", "P4", "P5"])
        for index in range(1, 6):
            paper = papers["P{}".format(index)]
            self.assertEqual(paper["status"], "readable", paper.get("failure"))
            self.assertEqual(int(paper["pages"]), index)
            self.assertEqual(int(paper["page_count"]), index)
        self.assertEqual(latest["status"], "ready")

    def test_progress_files_stay_valid_under_concurrency(self):
        batch = batch_service.create_batch("并发进度验证")
        batch_id = batch["batch_id"]
        prepared = ingest_service.ingest_async(
            batch_id, _build_paged_pdf(2, "progress"), "progress.pdf"
        )
        paper_id = prepared["paper_id"]

        def write_progress(done):
            repo.save_progress(
                batch_id,
                paper_id,
                {"status": "parsing", "page_done": done, "total_pages": 2},
            )

        threads = [
            threading.Thread(target=write_progress, args=(done,)) for done in range(12)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)

        progress = repo.load_progress(batch_id, paper_id)
        self.assertIn("page_done", progress)
        self.assertIsInstance(int(progress["page_done"]), int)


class SingleWriterTests(unittest.TestCase):
    def test_run_sync_serializes_all_writes(self):
        order = []
        lock = threading.Lock()

        def build(index):
            def run():
                with lock:
                    order.append(index)
                time.sleep(0.01)
                return index

            return run

        results = []

        def submit(index):
            results.append(WRITER.run_sync(build(index)))

        threads = [threading.Thread(target=submit, args=(index,)) for index in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)

        self.assertEqual(sorted(results), list(range(8)))
        self.assertEqual(len(order), 8)
        self.assertEqual(WRITER.stats()["max_concurrent"], 1)


if __name__ == "__main__":
    unittest.main()