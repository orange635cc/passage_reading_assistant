"""交叉引用、对象存储与偏移修复。"""

import re

from .errors import PdfError, PARSE_FAILED, PARSE_UNSUPPORTED, STAGE_CONTAINER
from .filters import decode_stream
from .lexer import Lexer, Ref, parse_indirect_object, parse_object

_OBJ_RE = re.compile(rb"(\d+)\s+(\d+)\s+obj\b")


def find_startxref(data):
    index = data.rfind(b"startxref")
    if index == -1:
        return None
    lexer = Lexer(data, index + 9)
    try:
        return int(lexer._read_token())
    except ValueError:
        return None


def repair_offsets(data):
    return {int(match.group(1)): match.start() for match in _OBJ_RE.finditer(data)}


class Document:
    def __init__(self, data):
        self.data = data
        self.offsets = repair_offsets(data)
        self._cache = {}
        self._streams = {}
        self.trailer = {}
        self._load_trailer()
        self._expand_objstms()
        if self.trailer.get("Encrypt") is not None:
            raise PdfError(PARSE_UNSUPPORTED, STAGE_CONTAINER, "encrypted pdf")
        self._reject_xfa()

    def _load_trailer(self):
        trailer = {}
        index = self.data.rfind(b"trailer")
        while index != -1:
            try:
                candidate = Lexer(self.data, index + 7).parse_object()
                if isinstance(candidate, dict):
                    for key, value in candidate.items():
                        if key not in trailer:
                            trailer[key] = value
                    if "Root" in candidate:
                        break
            except PdfError:
                pass
            index = self.data.rfind(b"trailer", 0, index)
        self.trailer = trailer
        if "Root" not in trailer:
            for num in self.offsets:
                try:
                    obj = self.get(num)
                except PdfError:
                    continue
                if isinstance(obj, dict) and str(obj.get("Type")) == "Catalog":
                    self.trailer["Root"] = Ref(num, 0)
                    break

    def _expand_objstms(self):
        for num in list(self.offsets.keys()):
            try:
                obj = self.get(num)
            except PdfError:
                continue
            if isinstance(obj, dict) and str(obj.get("Type")) == "ObjStm":
                self._index_objstm(num, obj)

    def _index_objstm(self, num, obj):
        count = obj.get("N")
        first = obj.get("First")
        if not isinstance(count, int) or not isinstance(first, int):
            return
        try:
            stream = self.get_stream(num)
        except PdfError:
            return
        header = stream[:first].split()
        pairs = []
        for i in range(0, min(len(header), count * 2), 2):
            try:
                pairs.append((int(header[i]), int(header[i + 1])))
            except (ValueError, IndexError):
                continue
        for inner_num, offset in pairs:
            if inner_num in self._cache or inner_num in self.offsets:
                continue
            try:
                self._cache[inner_num] = parse_object(stream, first + offset)
            except PdfError:
                continue

    def get(self, num):
        if num in self._cache:
            return self._cache[num]
        offset = self.offsets.get(num)
        if offset is None:
            raise PdfError(PARSE_FAILED, STAGE_CONTAINER, "missing object " + str(num))
        _n, _g, obj, stream = parse_indirect_object(self.data, offset)
        self._cache[num] = obj
        if stream is not None:
            self._streams[num] = stream
        return obj

    def resolve(self, obj):
        seen = 0
        while isinstance(obj, Ref) and seen < 32:
            obj = self.get(obj.num)
            seen += 1
        return obj

    def get_stream(self, num):
        obj = self.get(num)
        if not isinstance(obj, dict):
            return b""
        raw = self._streams.get(num)
        if raw is None:
            return b""
        filters = self.resolve(obj.get("Filter"))
        if isinstance(filters, list):
            filters = [str(self.resolve(item)) for item in filters]
        elif filters is not None:
            filters = str(filters)
        return decode_stream(raw, filters)

    def _reject_xfa(self):
        root = self.resolve(self.trailer.get("Root"))
        if not isinstance(root, dict):
            return
        acro = self.resolve(root.get("AcroForm"))
        if isinstance(acro, dict) and acro.get("XFA"):
            raise PdfError(PARSE_UNSUPPORTED, STAGE_CONTAINER, "xfa form")


def load_xref(data):
    return Document(data)


def expand_objstm(document, num):
    obj = document.get(num)
    if isinstance(obj, dict):
        document._index_objstm(num, obj)


def load_document(data):
    return Document(data)