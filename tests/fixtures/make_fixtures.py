"""生成 PDF 测试样本（仅使用标准库，可重复产出同名同内容文件）。"""

import json
import os
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST = "manifest.json"


def _stream(data, extra=b""):
    return (
        b"<< /Length " + str(len(data)).encode("ascii") + (b" " + extra if extra else b"") + b" >>\nstream\n"
        + data
        + b"\nendstream"
    )


def _flate(data):
    return _stream(zlib.compress(data), b"/Filter /FlateDecode")


def _build_pdf(objects, root=1, trailer_extra=b"", startxref_override=None):
    out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for num in sorted(objects):
        offsets[num] = len(out)
        out += ("%d 0 obj\n" % num).encode("ascii") + objects[num] + b"\nendobj\n"
    xref_pos = len(out)
    size = max(objects) + 1
    out += ("xref\n0 %d\n" % size).encode("ascii")
    out += b"0000000000 65535 f \n"
    for num in range(1, size):
        if num in offsets:
            out += ("%010d 00000 n \n" % offsets[num]).encode("ascii")
        else:
            out += b"0000000000 65535 f \n"
    out += ("trailer\n<< /Size %d /Root %d 0 R " % (size, root)).encode("ascii")
    out += trailer_extra + b">>\n"
    target = xref_pos if startxref_override is None else startxref_override
    out += ("startxref\n%d\n%%%%EOF\n" % target).encode("ascii")
    return bytes(out)


def _escape(text):
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _line(font_size, x, y, text):
    return (
        "BT /%s %.1f Tf 1 0 0 1 %.1f %.1f Tm (%s) Tj ET"
        % ("F1", font_size, x, y, _escape(text))
    ).encode("latin-1")


def _base_objects(content_obj, font_obj):
    return {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"
        ),
        4: content_obj,
        5: font_obj,
    }


_HELVETICA = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"


def build_simple_en():
    lines = [
        _line(11, 72, 720, "Reading assistants help researchers locate evidence across papers."),
        _line(11, 72, 706, "A reliable assistant reports the page and paragraph for every claim it makes."),
        _line(11, 72, 674, "This sample document contains two paragraphs on a single page."),
        _line(11, 72, 660, "It is used to verify page counting and paragraph segmentation in unit tests."),
    ]
    content = b"\n".join(lines)
    return _build_pdf(_base_objects(_flate(content), _HELVETICA))


def _cmap(text):
    mapping = {}
    ordered = []
    for char in text:
        if char not in mapping:
            mapping[char] = len(mapping) + 1
            ordered.append(char)
    entries = []
    for char in ordered:
        entries.append("<%04X> <%04X>" % (mapping[char], ord(char)))
    body = (
        "/CIDInit /ProcSet findresource begin\n"
        "12 dict begin\n"
        "begincmap\n"
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> def\n"
        "/CMapName /Adobe-Identity-UCS def\n"
        "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
        "%d beginbfchar\n%s\nendbfchar\n"
        "endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n"
        % (len(entries), "\n".join(entries))
    ).encode("ascii")
    return mapping, body


def _hex_text(text, mapping):
    return "<" + "".join("%04X" % mapping[char] for char in text) + ">"


def build_chinese():
    para1 = "本文提出一种面向文献阅读的检索方法。"
    para2 = "实验在中文语料上进行，结果显示检索命中率明显提升。"
    mapping, cmap = _cmap(para1 + para2)
    lines = [
        b"BT /F1 14 Tf 1 0 0 1 72 720 Tm " + _hex_text(para1, mapping).encode("ascii") + b" Tj ET",
        b"BT /F1 14 Tf 1 0 0 1 72 680 Tm " + _hex_text(para2, mapping).encode("ascii") + b" Tj ET",
    ]
    content = b"\n".join(lines)
    objects = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"
        ),
        4: _flate(content),
        5: (
            b"<< /Type /Font /Subtype /Type0 /BaseFont /SimSun /Encoding /Identity-H "
            b"/DescendantFonts [6 0 R] /ToUnicode 7 0 R >>"
        ),
        6: (
            b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /SimSun "
            b"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /DW 1000 >>"
        ),
        7: _stream(cmap),
    }
    return _build_pdf(objects)


def build_two_columns():
    lines = []
    rows = [
        (50, 700, "Left column paragraph one describes the research question."),
        (50, 686, "It contains two lines of text for segmentation."),
        (50, 652, "Left column paragraph two reports the main conclusion."),
        (320, 700, "Right column paragraph one lists the datasets used."),
        (320, 686, "The experiment uses two public corpora."),
        (320, 652, "Right column paragraph two states the limitation."),
    ]
    for x, y, text in rows:
        lines.append(_line(10, x, y, text))
    content = b"\n".join(lines)
    return _build_pdf(_base_objects(_stream(content), _HELVETICA))


def build_two_columns_v2():
    """规范双栏样本（T173）：几何满足 G1–G5。

    左栏 x=50（估算右缘约 295）、右栏 x=320（约 560）、栏间隙约 20pt 贯穿；
    含跨栏标题（y=750、起点 50、字号 16）、串栏行（同一 y 左右各一 span）、
    断词行（行尾 summa- 接次行小写 r）、同行拆分词（间距大于/小于阈值各一处）。
    """
    lines = [
        _line(16, 50, 750, "Cross-Column Title of the Sample Paper"),
    ]
    pairs = [
        (720, "The left column introduces the method in detail.",
              "The right column reports the datasets used here."),
        (706, "We evaluate retrieval quality on public corpora.",
              "Two benchmarks cover the domain of interest."),
        (692, "The model is trained with a standard objective.",
              "Results show a clear improvement over baselines."),
        (678, "Ablations confirm each component contributes.",
              "The evaluation protocol follows prior work."),
        (664, "We release code and data for reproduction.",
              "Limitations are discussed at the end."),
        (640, "The dataset summa-",
              "Additional rows keep the right column balanced."),
        (626, "ries are merged across lines.",
              "More rows for balance in the right column."),
        (590, "demon",
              "Right column keeps its own reading order."),
        (576, "state",
              "The gutter separates the two columns here."),
    ]
    for y, left, right in pairs:
        lines.append(_line(10, 50, y, left))
        lines.append(_line(10, 320, y, right))
    lines.append(_line(10, 78, 590, "strating"))
    lines.append(_line(10, 76, 576, "-of"))
    content = b"\n".join(lines)
    return _build_pdf(_base_objects(_stream(content), _HELVETICA))


def build_single_multispan():
    """单栏控制样本（T173）：同行多 span，验证单栏路径插空格与直拼。

    间距按 CHAR_WIDTH_FACTOR=0.5 估算：字号 11 下 "demon"（5 字符）估算宽
    27.5pt，span 右缘 x=99.5；第二 span x=110 → gap=10.5 ≥ 11×0.2 触发插
    空格；"state"（5 字符）估算宽 27.5，右缘 x=99.5，"-of…" x=102 →
    gap=2.5 < 2.2×size 阈值（2.2）→ 直拼。
    """
    lines = [
        _line(11, 72, 720, "This single column line carries one span only."),
        _line(11, 72, 700, "demon"),
        _line(11, 110, 700, "strating"),
        _line(11, 72, 680, "state"),
        _line(11, 102, 680, "-of-the-art"),
        _line(11, 72, 660, "The final line closes the page content."),
    ]
    content = b"\n".join(lines)
    return _build_pdf(_base_objects(_stream(content), _HELVETICA))


def build_no_text_layer():
    content = b"0.9 0.9 0.9 rg 40 40 500 700 re f\n1 0 0 rg 60 60 200 80 re f"
    return _build_pdf(_base_objects(_stream(content), _HELVETICA))



def build_broken_structure():
    return b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%%%EOF\n"


def build_encrypted():
    return _build_pdf(
        _base_objects(
            _flate(b"BT /F1 12 Tf 72 720 Td (secret text that must not be parsed) Tj ET"),
            _HELVETICA,
        ),
        trailer_extra=b"/Encrypt << /Filter /Standard /V 1 /R 2 /O (x) /U (y) /P -4 >> ",
    )


def build_all(target_dir=None):
    directory = target_dir or HERE
    os.makedirs(directory, exist_ok=True)
    manifest = {}

    simple = build_simple_en()
    _write(directory, "simple_en.pdf", simple)
    manifest["simple_en.pdf"] = {
        "page_count": 1,
        "paragraphs": 2,
        "failure": None,
        "notes": "英文文本层，两段，FlateDecode 内容流",
    }

    chinese = build_chinese()
    _write(directory, "chinese_cmap.pdf", chinese)
    manifest["chinese_cmap.pdf"] = {
        "page_count": 1,
        "paragraphs": 2,
        "failure": None,
        "notes": "Type0 + Identity-H + ToUnicode，两段中文",
    }

    columns = build_two_columns()
    _write(directory, "two_columns.pdf", columns)
    manifest["two_columns.pdf"] = {
        "page_count": 1,
        "paragraphs_min": 2,
        "failure": None,
        "notes": "双栏布局，未压缩内容流",
    }

    columns_v2 = build_two_columns_v2()
    _write(directory, "two_columns_v2.pdf", columns_v2)
    manifest["two_columns_v2.pdf"] = {
        "page_count": 1,
        "paragraphs_min": 2,
        "failure": None,
        "notes": "规范双栏（G1–G5）：跨栏标题、串栏行、断词行、拆分词",
    }

    multispan = build_single_multispan()
    _write(directory, "single_multispan.pdf", multispan)
    manifest["single_multispan.pdf"] = {
        "page_count": 1,
        "paragraphs_min": 1,
        "failure": None,
        "notes": "单栏控制样本：同行多 span（间距大于/小于阈值）",
    }

    notext = build_no_text_layer()
    _write(directory, "no_text_layer.pdf", notext)
    manifest["no_text_layer.pdf"] = {
        "page_count": 1,
        "paragraphs": 0,
        "failure": "E_NO_TEXT_LAYER",
        "notes": "仅图形指令，无文本层",
    }

    corrupt = _build_pdf(
        _base_objects(
            _flate(b"\n".join([
                _line(11, 72, 720, "Corrupt xref sample still carries a readable object table."),
                _line(11, 72, 706, "The parser must repair offsets before reading the page tree."),
                _line(11, 72, 674, "Two paragraphs are expected after segmentation on this page."),
                _line(11, 72, 660, "This line keeps the paragraph long enough for the text check."),
            ])),
            _HELVETICA,
        ),
        startxref_override=999999,
    )
    _write(directory, "corrupt_xref.pdf", corrupt)
    manifest["corrupt_xref.pdf"] = {
        "page_count": 1,
        "paragraphs": 2,
        "failure": None,
        "notes": "startxref 指向错误偏移，依赖对象偏移修复",
    }

    broken = build_broken_structure()
    _write(directory, "broken_structure.pdf", broken)
    manifest["broken_structure.pdf"] = {
        "failure": "E_PARSE_FAILED",
        "notes": "缺少 catalog 与 pages 树",
    }

    encrypted = build_encrypted()
    _write(directory, "encrypted.pdf", encrypted)
    manifest["encrypted.pdf"] = {
        "failure": "E_PARSE_UNSUPPORTED",
        "notes": "trailer 声明 Encrypt",
    }

    path = os.path.join(directory, MANIFEST)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    return manifest


def _write(directory, name, data):
    path = os.path.join(directory, name)
    with open(path, "wb") as handle:
        handle.write(data)


def ensure():
    manifest_path = os.path.join(HERE, MANIFEST)
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as handle:
                manifest = json.load(handle)
            if all(os.path.exists(os.path.join(HERE, name)) for name in manifest):
                return manifest
        except (OSError, ValueError):
            pass
    return build_all()


def path_for(name):
    ensure()
    return os.path.join(HERE, name)


if __name__ == "__main__":
    result = build_all()
    for name in sorted(result):
        size = os.path.getsize(os.path.join(HERE, name))
        print("%-24s %6d bytes  %s" % (name, size, result[name]["notes"]))