"""字体映射与 CMap 解析。"""

import math
import re

from .errors import PdfError
from .lexer import Ref

_BFCHAR = re.compile(rb"beginbfchar(.*?)endbfchar", re.S)
_BFRANGE = re.compile(rb"beginbfrange(.*?)endbfrange", re.S)
_HEX = re.compile(rb"<([0-9A-Fa-f]+)>")
_RANGE = re.compile(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(<([0-9A-Fa-f]+)>|\[(.*?)\])", re.S)


def _hex_to_text(hex_bytes):
    raw = bytes.fromhex(hex_bytes.decode("ascii"))
    if len(raw) % 2:
        raw += b"\x00"
    try:
        return raw.decode("utf-16-be")
    except UnicodeDecodeError:
        return raw.decode("latin-1", "replace")


def parse_cmap(data):
    mapping = {}
    for block in _BFCHAR.findall(data):
        tokens = _HEX.findall(block)
        for index in range(0, len(tokens) - 1, 2):
            try:
                code = int(tokens[index], 16)
                mapping[code] = _hex_to_text(tokens[index + 1])
            except (ValueError, UnicodeDecodeError):
                continue
    for block in _BFRANGE.findall(data):
        for match in _RANGE.finditer(block):
            try:
                low = int(match.group(1), 16)
                high = int(match.group(2), 16)
            except ValueError:
                continue
            if match.group(3).startswith(b"<"):
                base_hex = match.group(4)
                base_raw = bytes.fromhex(base_hex.decode("ascii"))
                if len(base_raw) < 2:
                    base_raw = base_raw + b"\x00"
                base_int = int.from_bytes(base_raw, "big")
                width = len(base_raw)
                for offset in range(high - low + 1):
                    value = (base_int + offset).to_bytes(width, "big")
                    mapping[low + offset] = value.decode("utf-16-be", "replace")
            else:
                items = _HEX.findall(match.group(5))
                for offset, item in enumerate(items):
                    if low + offset > high:
                        break
                    try:
                        mapping[low + offset] = _hex_to_text(item)
                    except (ValueError, UnicodeDecodeError):
                        continue
    return mapping


class FontDecoder:
    def __init__(self, mapping=None, code_width=1, widths=None, first_char=0, default_width=0):
        self.mapping = mapping or {}
        self.code_width = code_width
        self.widths = widths if widths else None
        self.first_char = first_char
        self.default_width = default_width

    def decode(self, data):
        if not self.mapping:
            return data.decode("latin-1", "replace")
        step = self.code_width
        out = []
        for index in range(0, len(data), step):
            chunk = data[index : index + step]
            code = int.from_bytes(chunk, "big")
            out.append(self.mapping.get(code, "\uFFFD"))
        return "".join(out)

    def measure(self, data, size):
        """精确宽度测量（r8 组 2）：按原始编码字节查 /Widths 求和。

        返回 pt 浮点；无宽度表、码位越界、宽度项非数值时返回 None
        （G7 同源约束：不抛异常）；decoder 无状态可并发复用。
        """
        if not self.widths or not data:
            return None
        try:
            size_value = float(size)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(size_value) or size_value <= 0:
            return None
        step = self.code_width
        total = 0.0
        for index in range(0, len(data), step):
            code = int.from_bytes(data[index : index + step], "big")
            if code < self.first_char:
                return None
            offset = code - self.first_char
            if offset >= len(self.widths):
                return None
            item = self.widths[offset]
            try:
                width = float(item)
            except (TypeError, ValueError):
                return None
            if not math.isfinite(width) or width < 0:
                return None
            total += width
        if total <= 0:
            return None
        return total / 1000.0 * size_value


def _parse_simple_widths(document, font):
    first_char = 0
    widths = None
    first_raw = document.resolve(font.get("FirstChar"))
    if isinstance(first_raw, (int, float)):
        first_char = int(first_raw)
    raw = document.resolve(font.get("Widths"))
    if isinstance(raw, list) and raw:
        widths = raw
    return first_char, widths


def _parse_type0_widths(document, font):
    widths = {}
    default = 0
    descendant = font.get("DescendantFonts")
    descendant = document.resolve(descendant)
    if isinstance(descendant, list) and descendant:
        child = document.resolve(descendant[0])
        if isinstance(child, dict):
            dw = document.resolve(child.get("DW"))
            if isinstance(dw, (int, float)):
                default = float(dw)
            w_raw = document.resolve(child.get("W"))
            if isinstance(w_raw, list):
                index = 0
                while index < len(w_raw):
                    start = w_raw[index]
                    value = w_raw[index + 1] if index + 1 < len(w_raw) else None
                    if isinstance(start, (int, float)) and isinstance(value, list):
                        for offset, item in enumerate(value):
                            if isinstance(item, (int, float)):
                                widths[int(start) + offset] = float(item)
                        index += 2
                        continue
                    end = value
                    if isinstance(start, (int, float)) and isinstance(end, (int, float)):
                        width_value = w_raw[index + 2] if index + 2 < len(w_raw) else None
                        if isinstance(width_value, (int, float)):
                            for code in range(int(start), int(end) + 1):
                                widths[code] = float(width_value)
                        index += 3
                        continue
                    index += 1
    return widths, default


class _Type0WidthDecoder(FontDecoder):
    """Type0（CID）宽度代理：共享映射，measure 走 /W 码位表。"""

    def __init__(self, base, cid_widths, cid_default):
        super().__init__(base.mapping, base.code_width)
        self._base = base
        self._cid_widths = cid_widths
        self._cid_default = cid_default

    def decode(self, data):
        return self._base.decode(data)

    def measure(self, data, size):
        if not data:
            return None
        try:
            size_value = float(size)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(size_value) or size_value <= 0:
            return None
        step = self.code_width
        total = 0.0
        for index in range(0, len(data), step):
            code = int.from_bytes(data[index : index + step], "big")
            width = self._cid_widths.get(code, self._cid_default)
            if not isinstance(width, (int, float)):
                return None
            total += width
        if total <= 0:
            return None
        return total / 1000.0 * size_value


_EMPTY = FontDecoder()


def build_decoder(document, font_ref):
    font = document.resolve(font_ref)
    if not isinstance(font, dict):
        return _EMPTY
    mapping = {}
    code_width = 1
    subtype = str(font.get("Subtype"))
    encoding = document.resolve(font.get("Encoding"))
    if subtype == "Type0" or str(encoding) in ("Identity-H", "Identity-V"):
        code_width = 2
    to_unicode = font.get("ToUnicode")
    if isinstance(to_unicode, Ref):
        try:
            mapping = parse_cmap(document.get_stream(to_unicode.num))
        except PdfError:
            mapping = {}
    decoder = FontDecoder(mapping, code_width)
    if subtype == "Type0":
        cid_widths, cid_default = _parse_type0_widths(document, font)
        if cid_widths or cid_default:
            return _Type0WidthDecoder(decoder, cid_widths, cid_default)
        return decoder
    first_char, widths = _parse_simple_widths(document, font)
    if widths:
        decoder = FontDecoder(
            mapping, code_width, widths=widths, first_char=first_char
        )
    return decoder


def decode_bytes(data, decoder=None):
    return (decoder or _EMPTY).decode(data)