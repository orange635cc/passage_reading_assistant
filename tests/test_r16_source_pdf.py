"""r16 组 1：PDF 原文生命周期（tasks 1.1~1.5，unittest 零依赖、临时数据目录）。"""

import os
import tempfile
import unittest
import zipfile
from unittest import mock

from app import source_service
from infra.errors import AppError
from infra.store import backup, paths, quota

BID = "b_20260101120000_abcd"
PID = "P1"
PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


class SourcePdfLifecycleTests(unittest.TestCase):
    def setUp(self):
        self._orig = paths._DATA_DIR
        self._tmp = tempfile.TemporaryDirectory()
        paths.set_data_dir(self._tmp.name)
        quota.invalidate()
        self.paper_dir = os.path.join(self._tmp.name, "batches", BID, "papers", PID)
        os.makedirs(self.paper_dir, exist_ok=True)

    def tearDown(self):
        if self._orig:
            paths.set_data_dir(self._orig)
        else:
            paths.set_data_dir(tempfile.mkdtemp())
        quota.invalidate()
        self._tmp.cleanup()

    def test_save_and_read_roundtrip(self):
        meta = source_service.save_source(BID, PID, PDF, None)
        self.assertTrue(meta["available"])
        self.assertEqual(meta["bytes"], len(PDF))
        source_path = os.path.join(self.paper_dir, "source.pdf")
        self.assertTrue(os.path.isfile(source_path))
        with open(source_path, "rb") as handle:
            self.assertEqual(handle.read(5), b"%PDF-")
        self.assertEqual(source_service.read_source(BID, PID), PDF)
        self.assertTrue(source_service.has_source(BID, PID))

    def test_remove_source(self):
        source_service.save_source(BID, PID, PDF)
        self.assertTrue(source_service.remove_source(BID, PID))
        self.assertFalse(source_service.has_source(BID, PID))
        self.assertFalse(source_service.remove_source(BID, PID))

    def test_magic_rejected(self):
        with self.assertRaises(AppError) as caught:
            source_service.save_source(BID, PID, b"NOT-A-PDF")
        self.assertEqual(caught.exception.code, "E_FILE_TYPE")
        self.assertFalse(source_service.has_source(BID, PID))

    def test_oversize_rejected(self):
        with mock.patch.object(source_service, "MAX_SOURCE_BYTES", 10):
            with self.assertRaises(AppError) as caught:
                source_service.save_source(BID, PID, b"%PDF-1.7-too-long")
        self.assertEqual(caught.exception.code, "E_FILE_SIZE")

    def test_quota_precheck_blocks(self):
        with mock.patch.object(
            source_service.quota, "precheck", side_effect=AppError("E_STORAGE_QUOTA")
        ):
            with self.assertRaises(AppError) as caught:
                source_service.save_source(BID, PID, PDF)
        self.assertEqual(caught.exception.code, "E_STORAGE_QUOTA")
        self.assertFalse(source_service.has_source(BID, PID))

    def test_atomic_no_tmp_residue(self):
        source_service.save_source(BID, PID, PDF)
        leftovers = [name for name in os.listdir(self.paper_dir) if name.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_read_missing_raises_not_found(self):
        with self.assertRaises(AppError) as caught:
            source_service.read_source(BID, PID)
        self.assertEqual(caught.exception.code, "E_NOT_FOUND")

    def test_paper_id_sandbox(self):
        with self.assertRaises(AppError) as caught:
            source_service.save_source(BID, "../evil", PDF)
        self.assertEqual(caught.exception.code, "E_PATH_FORBIDDEN")

    def test_disabled_switch_stops_new_writes(self):
        with mock.patch.object(source_service, "SOURCE_PDF_STORE_ENABLED", False):
            meta = source_service.save_source(BID, PID, PDF)
        self.assertFalse(meta["available"])
        self.assertFalse(os.path.isfile(os.path.join(self.paper_dir, "source.pdf")))

    def test_source_meta_has_no_path_or_filename(self):
        source_service.save_source(BID, PID, PDF)
        meta = source_service.source_meta(BID, PID)
        self.assertTrue(meta["available"])
        self.assertGreater(meta["bytes"], 0)
        dumped = repr(meta)
        self.assertNotIn("source.pdf", dumped)
        self.assertNotIn(self.paper_dir.replace("\\", "/"), dumped)

    def test_backup_excludes_source_pdf(self):
        source_service.save_source(BID, PID, PDF)
        with open(os.path.join(self.paper_dir, "meta.json"), "w", encoding="utf-8") as handle:
            handle.write('{"paper_id":"P1"}')
        out_dir = tempfile.mkdtemp()
        target = os.path.join(out_dir, "workspace.zip")
        backup.export_zip(target)
        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
        self.assertFalse(any(name.endswith("source.pdf") for name in names))
        self.assertFalse(any(name.lower().endswith(".pdf") for name in names))
        self.assertTrue(any(name.endswith("meta.json") for name in names))


if __name__ == "__main__":
    unittest.main()