"""PDF 解析编排入口。"""

import math

from core.lang import detect_paper_language, detect_paragraph_lang
from infra import logger

from .content import iter_text_spans
from .errors import (
    FILE_TYPE,
    NO_TEXT_LAYER,
    PARSE_FAILED,
    STAGE_CHECK,
    STAGE_CONTAINER,
    STAGE_CONTENT,
    TEXT_UNREADABLE,
    PdfError,
)
from .fonts import FontDecoder, build_decoder
from .layout import detect_layout
from .pages import iter_pages, page_count, resolve_resources
from .segment import lines_to_paragraphs
from .textcheck import garbled_ratio, has_text_layer, printable_ratio
from .xref import Document

from .lexer import Ref

_MAGIC = b"%PDF-"


def _page_content(document, page):
    contents = page.get("Contents")
    resolved = document.resolve(contents)
    if isinstance(contents, list):
        chunks = []
        for item in contents:
            if isinstance(item, Ref):
                try:
                    chunks.append(document.get_stream(item.num))
                except PdfError:
                    continue
        return b"\n".join(chunks)
    if isinstance(contents, Ref):
        try:
            return document.get_stream(contents.num)
        except PdfError:
            return b""
    if isinstance(resolved, dict):
        return b""
    return b""


def _language(text):
    chinese = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
    latin = sum(1 for char in text if char.isascii() and char.isalpha())
    if chinese and chinese >= latin:
        return "zh"
    if latin:
        return "en"
    return "other"


def _page_width(page, spans):
    """MediaBox 宽读取（T169）；缺失或异常时以 span 最大右缘兜底。"""
    try:
        box = page.get("MediaBox")
        if isinstance(box, list) and len(box) == 4:
            width = float(box[2]) - float(box[0])
            if math.isfinite(width) and width > 0:
                return width
    except (TypeError, ValueError):
        pass
    if spans:
        try:
            return max(float(span.get("x", 0.0)) for span in spans) + 1.0
        except (TypeError, ValueError):
            return None
    return None


def _log_layout(page_index, info):
    mode = info.get("mode", "undetermined")
    reason = info.get("reason", "")
    rows = info.get("rows", 0)
    gutter = info.get("gutter")
    gutter_text = "[%s,%s]" % tuple(gutter) if gutter else "[]"
    if reason.startswith("layout_error"):
        logger.get_logger().warning(
            "layout_decided page=%s mode=%s reason=%s rows=%s gutter=%s",
            page_index, mode, reason, rows, gutter_text,
        )
    else:
        logger.get_logger().info(
            "layout_decided page=%s mode=%s reason=%s rows=%s gutter=%s",
            page_index, mode, reason, rows, gutter_text,
        )


def extract_pdf(data, filename, progress_cb=None, deadline=None):
    if not isinstance(data, (bytes, bytearray)):
        raise PdfError(FILE_TYPE, STAGE_CONTAINER, "empty payload")
    if not bytes(data[:5]) == _MAGIC:
        raise PdfError(FILE_TYPE, STAGE_CONTAINER, "missing %PDF- magic")
    document = Document(bytes(data))
    total_pages = page_count(document)
    font_cache = {}
    paragraphs = []
    per_page = []
    layout_stats = {"two_column_pages": 0, "single_pages": 0, "undetermined_pages": []}
    for page_index, page, resources in iter_pages(document):
        raw = _page_content(document, page)
        font_dict = resolve_resources(document, resources).get("Font")
        font_dict = document.resolve(font_dict)
        if not isinstance(font_dict, dict):
            font_dict = {}
        spans = []
        for text_bytes, x, y, font_name, size in iter_text_spans(raw):
            decoder = FontDecoder()
            ref = font_dict.get(font_name) if font_name else None
            if isinstance(ref, Ref):
                decoder = font_cache.get(ref.num)
                if decoder is None:
                    decoder = build_decoder(document, ref)
                    font_cache[ref.num] = decoder
            text = decoder.decode(text_bytes)
            if text.strip():
                span = {"text": text, "x": x, "y": y, "size": size}
                width = decoder.measure(text_bytes, size)
                if width is not None and math.isfinite(width) and width > 0:
                    span["width"] = width
                spans.append(span)
        width = _page_width(page, spans)
        info = detect_layout(spans, width)
        _log_layout(page_index, info)
        if info["mode"] == "two_column":
            layout_stats["two_column_pages"] += 1
        elif info["mode"] == "single":
            layout_stats["single_pages"] += 1
        else:
            if len(layout_stats["undetermined_pages"]) < 10:
                layout_stats["undetermined_pages"].append(page_index)
        page_paragraphs = lines_to_paragraphs(spans, page_index, page_width=width)
        for paragraph in page_paragraphs:
            paragraph["lang"] = detect_paragraph_lang(paragraph.get("text", ""))
        paragraphs.extend(page_paragraphs)
        per_page.append(len(page_paragraphs))
        if progress_cb and (page_index % 10 == 0 or page_index == total_pages):
            progress_cb(page_index, total_pages)
    body = "".join(paragraph.get("text", "") for paragraph in paragraphs[:10])
    ratio = printable_ratio(body)
    garble = garbled_ratio(body)
    if not has_text_layer(paragraphs) or ratio < 0.5:
        raise PdfError(NO_TEXT_LAYER, STAGE_CHECK, "no extractable text layer")
    if garble > 0.3:
        raise PdfError(TEXT_UNREADABLE, STAGE_CHECK, "text garbled ratio too high")
    return {
        "page_count": total_pages,
        "language": detect_paper_language(paragraphs),
        "printable_ratio": round(ratio, 4),
        "paragraphs": paragraphs,
        "per_page": per_page,
        "layout_stats": layout_stats,
        "failure": None,
    }