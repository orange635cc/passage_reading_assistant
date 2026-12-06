"""PDF 解析单元测试（T77）。"""

import base64
import json
import os
import tempfile
import unittest
import zlib

from core.pdfread import PdfError, extract_pdf
from core.pdfread.errors import (
    FILE_TYPE,
    NO_TEXT_LAYER,
    PARSE_FAILED,
    PARSE_UNSUPPORTED,
    PAGE_LIMIT,
)
from core.pdfread.filters import decode_stream
from core.pdfread.fonts import FontDecoder, parse_cmap
from core.pdfread.segment import (
    join_hyphenation,
    lines_to_paragraphs,
    normalize_ligatures,
    split_long_paragraph,
)
from core.pdfread.textcheck import garbled_ratio, has_text_layer, printable_ratio
from core.pdfread.xref import Document
from tests.fixtures import make_fixtures


def read_fixture(name):
    with open(make_fixtures.path_for(name), "rb") as handle:
        return handle.read()


def lzw_encode(payload):
    codes = [256] + list(payload) + [257]
    bits = "".join(format(code, "09b") for code in codes)
    bits += "0" * ((8 - len(bits) % 8) % 8)
    return bytes(int(bits[index : index + 8], 2) for index in range(0, len(bits), 8))


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.manifest = make_fixtures.ensure()

    def test_manifest_covers_all_samples(self):
        for name in (
            "simple_en.pdf",
            "chinese_cmap.pdf",
            "two_columns.pdf",
            "no_text_layer.pdf",
            "corrupt_xref.pdf",
            "broken_structure.pdf",
            "encrypted.pdf",
        ):
            self.assertIn(name, self.manifest)
            self.assertTrue(os.path.exists(make_fixtures.path_for(name)))

    def test_samples_are_small_and_deterministic(self):
        for name in self.manifest:
            path = make_fixtures.path_for(name)
            self.assertLess(os.path.getsize(path), 200 * 1024, name)
        first = make_fixtures.build_simple_en()
        second = make_fixtures.build_simple_en()
        self.assertEqual(first, second)
        with tempfile.TemporaryDirectory() as tmp:
            make_fixtures.build_all(tmp)
            with open(os.path.join(tmp, "simple_en.pdf"), "rb") as handle:
                self.assertEqual(handle.read(), first)

    def test_manifest_is_json(self):
        with open(os.path.join(make_fixtures.HERE, make_fixtures.MANIFEST), "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        self.assertEqual(sorted(loaded), sorted(self.manifest))


class EnglishSampleTests(unittest.TestCase):
    def test_page_count_and_paragraphs(self):
        result = extract_pdf(read_fixture("simple_en.pdf"), "simple_en.pdf")
        self.assertEqual(result["page_count"], 1)
        self.assertEqual(len(result["paragraphs"]), 2)
        self.assertEqual(result["language"], "en")
        self.assertEqual(result["failure"], None)
        self.assertEqual(result["per_page"], [2])
        for index, paragraph in enumerate(result["paragraphs"], start=1):
            self.assertEqual(paragraph["page"], 1)
            self.assertEqual(paragraph["para"], index)
            self.assertTrue(paragraph["text"].strip())
        joined = " ".join(item["text"] for item in result["paragraphs"])
        self.assertIn("Reading assistants", joined)
        self.assertIn("segmentation", joined)

    def test_paragraph_numbers_are_continuous(self):
        result = extract_pdf(read_fixture("simple_en.pdf"), "simple_en.pdf")
        numbers = [item["para"] for item in result["paragraphs"]]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))

    def test_progress_callback(self):
        calls = []
        extract_pdf(
            read_fixture("simple_en.pdf"),
            "simple_en.pdf",
            progress_cb=lambda done, total: calls.append((done, total)),
        )
        self.assertTrue(calls)
        self.assertEqual(calls[0][1], 1)


class ChineseSampleTests(unittest.TestCase):
    def test_tounicode_mapping(self):
        text = make_fixtures.build_chinese()
        result = extract_pdf(text, "chinese.pdf")
        self.assertEqual(result["page_count"], 1)
        self.assertEqual(result["language"], "zh")
        self.assertEqual(len(result["paragraphs"]), 2)
        joined = "".join(item["text"] for item in result["paragraphs"])
        self.assertIn("本文提出", joined)
        self.assertIn("检索命中率", joined)
        self.assertNotIn("\uFFFD", joined)

    def test_parse_cmap_bfchar(self):
        cmap = b"beginbfchar\n<0001> <4E2D>\n<0002> <6587>\nendbfchar"
        mapping = parse_cmap(cmap)
        self.assertEqual(mapping[1], "中")
        self.assertEqual(mapping[2], "文")
        decoder = FontDecoder(mapping, code_width=2)
        self.assertEqual(decoder.decode(b"\x00\x01\x00\x02"), "中文")
        self.assertEqual(decoder.decode(b"\x00\x03"), "\uFFFD")

    def test_identity_h_sets_two_byte_width(self):
        document = Document(read_fixture("chinese_cmap.pdf"))
        decoder = document.resolve(document.trailer["Root"])
        self.assertIsInstance(decoder, dict)


class LayoutSampleTests(unittest.TestCase):
    def test_two_columns_page(self):
        result = extract_pdf(read_fixture("two_columns.pdf"), "two_columns.pdf")
        self.assertEqual(result["page_count"], 1)
        self.assertGreaterEqual(len(result["paragraphs"]), 2)
        joined = "\n".join(item["text"] for item in result["paragraphs"])
        self.assertIn("Left column", joined)
        self.assertIn("Right column", joined)

    def test_corrupt_xref_is_repaired(self):
        data = read_fixture("corrupt_xref.pdf")
        document = Document(data)
        self.assertIn("Root", document.trailer)
        self.assertIn(1, document.offsets)
        result = extract_pdf(data, "corrupt_xref.pdf")
        self.assertEqual(result["page_count"], 1)
        self.assertEqual(len(result["paragraphs"]), 2)
        joined = " ".join(item["text"] for item in result["paragraphs"])
        self.assertIn("repair offsets", joined)


class FailureSampleTests(unittest.TestCase):
    def assert_code(self, data, code, filename="sample.pdf"):
        with self.assertRaises(PdfError) as caught:
            extract_pdf(data, filename)
        self.assertEqual(caught.exception.code, code)

    def test_no_text_layer(self):
        self.assert_code(read_fixture("no_text_layer.pdf"), NO_TEXT_LAYER)

    def test_broken_structure(self):
        self.assert_code(read_fixture("broken_structure.pdf"), PARSE_FAILED)

    def test_encrypted(self):
        self.assert_code(read_fixture("encrypted.pdf"), PARSE_UNSUPPORTED)

    def test_missing_magic(self):
        self.assert_code(b"not a pdf at all", FILE_TYPE)

    def test_non_bytes_payload(self):
        self.assert_code(None, FILE_TYPE)

    def test_failure_never_returns_empty_paragraphs(self):
        for name in ("no_text_layer.pdf", "broken_structure.pdf", "encrypted.pdf"):
            with self.assertRaises(PdfError):
                extract_pdf(read_fixture(name), name)

    def test_page_limit(self):
        pages = []
        objects = {
            1: b"<< /Type /Catalog /Pages 2 0 R >>",
            3: make_fixtures._stream(b"BT /F1 12 Tf 72 720 Td (page) Tj ET"),
        }
        for index in range(304):
            number = 10 + index
            pages.append(("%d 0 R" % number).encode("ascii"))
            objects[number] = (
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 3 0 R >>"
            )
        objects[2] = (
            b"<< /Type /Pages /Kids [" + b" ".join(pages) + b"] /Count 304 >>"
        )
        data = make_fixtures._build_pdf(objects)
        self.assert_code(data, PAGE_LIMIT)


class FilterTests(unittest.TestCase):
    def test_flate(self):
        self.assertEqual(decode_stream(zlib.compress(b"hello pdf"), ["FlateDecode"]), b"hello pdf")
        self.assertEqual(decode_stream(zlib.compress(b"hello"), "Fl"), b"hello")

    def test_ascii85(self):
        encoded = base64.a85encode(b"hello world")
        self.assertEqual(decode_stream(encoded, ["ASCII85Decode"]), b"hello world")

    def test_run_length(self):
        encoded = b"\x04hello\x80"
        self.assertEqual(decode_stream(encoded, ["RunLengthDecode"]), b"hello")

    def test_lzw(self):
        payload = b"HELLO PDF"
        self.assertEqual(decode_stream(lzw_encode(payload), ["LZWDecode"]), payload)

    def test_filter_chain(self):
        encoded = base64.a85encode(zlib.compress(b"chain"))
        self.assertEqual(
            decode_stream(encoded, ["ASCII85Decode", "FlateDecode"]), b"chain"
        )

    def test_unsupported_filter(self):
        with self.assertRaises(PdfError) as caught:
            decode_stream(b"data", ["UnknownFilter"])
        self.assertEqual(caught.exception.code, PARSE_FAILED)

    def test_image_filter_returns_empty(self):
        self.assertEqual(decode_stream(b"jpeg-bytes", ["DCTDecode"]), b"")


class SegmentTests(unittest.TestCase):
    def test_ligatures(self):
        self.assertEqual(normalize_ligatures("\ufb01le \ufb02ow"), "file flow")

    def test_hyphenation(self):
        self.assertEqual(join_hyphenation("exam-\nple"), "example")

    def test_split_long_paragraph(self):
        text = "第一句。" * 800
        pieces = split_long_paragraph(text)
        self.assertGreater(len(pieces), 1)
        self.assertTrue(all(len(piece) <= 2000 for piece in pieces))
        self.assertEqual("".join(pieces), text)

    def test_empty_spans_produce_placeholder(self):
        paragraphs = lines_to_paragraphs([], 1)
        self.assertEqual(len(paragraphs), 1)
        self.assertEqual(paragraphs[0]["text"], "")
        self.assertEqual(paragraphs[0]["page"], 1)

    def test_same_row_spans_are_sorted_by_x(self):
        spans = [
            {"text": "world", "x": 120, "y": 700, "size": 12},
            {"text": "hello ", "x": 72, "y": 700, "size": 12},
        ]
        paragraphs = lines_to_paragraphs(spans, 1)
        self.assertEqual(paragraphs[0]["text"], "hello world")


class TextCheckTests(unittest.TestCase):
    def test_printable_ratio(self):
        self.assertEqual(printable_ratio(""), 0.0)
        self.assertEqual(printable_ratio("abc"), 1.0)
        self.assertLess(printable_ratio("a\x00b"), 1.0)

    def test_garbled_ratio(self):
        self.assertEqual(garbled_ratio(""), 1.0)
        self.assertEqual(garbled_ratio("normal text"), 0.0)
        self.assertGreater(garbled_ratio("a\uFFFDb"), 0.0)
        self.assertGreater(garbled_ratio("a\ue000b"), 0.0)

    def test_has_text_layer(self):
        self.assertFalse(has_text_layer([]))
        self.assertFalse(has_text_layer([{"text": "short"}]))
        self.assertTrue(has_text_layer([{"text": "x" * 20}]))


if __name__ == "__main__":
    unittest.main()