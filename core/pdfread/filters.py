"""流滤镜解码：Flate / ASCII85 / RunLength / LZW。"""

import zlib

from .errors import PdfError, PARSE_FAILED, STAGE_CONTENT

MAX_STREAM_OUTPUT = 32 * 1024 * 1024


def _flate(data):
    try:
        result = zlib.decompress(data)
    except zlib.error:
        try:
            result = zlib.decompress(data, -15)
        except zlib.error:
            decompressor = zlib.decompressobj()
            try:
                result = decompressor.decompress(data)
            except zlib.error as exc:
                raise PdfError(PARSE_FAILED, STAGE_CONTENT, "flate: " + str(exc))
    return result


def _ascii85(data):
    payload = data
    start = payload.find(b"<~")
    if start != -1:
        payload = payload[start + 2 :]
    end = payload.find(b"~>")
    if end != -1:
        payload = payload[:end]
    out = bytearray()
    group = []
    for byte in payload:
        if byte in b"\x00\t\n\x0c\r ":
            continue
        if byte == ord("z") and not group:
            out.extend(b"\x00\x00\x00\x00")
            continue
        if byte < 33 or byte > 117:
            raise PdfError(PARSE_FAILED, STAGE_CONTENT, "ascii85 invalid byte")
        group.append(byte - 33)
        if len(group) == 5:
            value = 0
            for digit in group:
                value = value * 85 + digit
            out.extend(value.to_bytes(4, "big"))
            group = []
    if group:
        pad = 5 - len(group)
        group += [84] * pad
        value = 0
        for digit in group:
            value = value * 85 + digit
        out.extend(value.to_bytes(4, "big")[: 4 - pad])
    return bytes(out)


def _runlength(data):
    out = bytearray()
    index = 0
    length = len(data)
    while index < length:
        marker = data[index]
        index += 1
        if marker == 128:
            break
        if marker < 128:
            count = marker + 1
            out.extend(data[index : index + count])
            index += count
        else:
            if index >= length:
                break
            out.extend(bytes([data[index]]) * (257 - marker))
            index += 1
    return bytes(out)


def _lzw(data, early=1):
    out = bytearray()
    table = {i: bytes([i]) for i in range(256)}
    next_code = 258
    code_width = 9
    bit_buffer = 0
    bit_count = 0
    previous = None
    for byte in data:
        bit_buffer = (bit_buffer << 8) | byte
        bit_count += 8
        while bit_count >= code_width:
            bit_count -= code_width
            code = (bit_buffer >> bit_count) & ((1 << code_width) - 1)
            if code == 256:
                table = {i: bytes([i]) for i in range(256)}
                next_code = 258
                code_width = 9
                previous = None
                continue
            if code == 257:
                return bytes(out)
            if code in table:
                entry = table[code]
            elif code == next_code and previous is not None:
                entry = previous + previous[:1]
            else:
                raise PdfError(PARSE_FAILED, STAGE_CONTENT, "lzw invalid code")
            out.extend(entry)
            if previous is not None:
                table[next_code] = previous + entry[:1]
                next_code += 1
            previous = entry
            if next_code + early >= (1 << code_width) and code_width < 12:
                code_width += 1
    return bytes(out)


_DECODERS = {
    "FlateDecode": _flate,
    "Fl": _flate,
    "ASCII85Decode": _ascii85,
    "A85": _ascii85,
    "RunLengthDecode": _runlength,
    "RL": _runlength,
    "LZWDecode": _lzw,
    "LZW": _lzw,
}


def decode_stream(data, filters):
    if not filters:
        return data
    if isinstance(filters, str):
        filters = [filters]
    result = data
    for name in filters:
        if name in ("DCTDecode", "DCT", "JPXDecode", "CCITTFaxDecode", "JBIG2Decode"):
            return b""
        decoder = _DECODERS.get(name)
        if decoder is None:
            raise PdfError(PARSE_FAILED, STAGE_CONTENT, "unsupported filter: " + str(name))
        result = decoder(result)
        if len(result) > MAX_STREAM_OUTPUT:
            raise PdfError(PARSE_FAILED, STAGE_CONTENT, "stream output too large")
    return result