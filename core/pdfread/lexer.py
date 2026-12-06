"""PDF 对象词法与语法解析。"""

from .errors import PdfError, PARSE_FAILED

WHITESPACE = b"\x00\t\n\x0c\r "
DELIMITERS = b"()<>[]{}/%"


class Ref:
    __slots__ = ("num", "gen")

    def __init__(self, num, gen=0):
        self.num = num
        self.gen = gen

    def __repr__(self):
        return "Ref({},{})".format(self.num, self.gen)

    def __eq__(self, other):
        return isinstance(other, Ref) and other.num == self.num and other.gen == self.gen

    def __hash__(self):
        return hash((self.num, self.gen))


class Name(str):
    pass


class Lexer:
    def __init__(self, data, pos=0):
        self.data = data
        self.pos = pos
        self.n = len(data)

    def skip_ws(self):
        while self.pos < self.n:
            ch = self.data[self.pos]
            if ch in WHITESPACE:
                self.pos += 1
            elif ch == 0x25:
                while self.pos < self.n and self.data[self.pos] not in b"\r\n":
                    self.pos += 1
            else:
                break

    def _read_token(self):
        self.skip_ws()
        start = self.pos
        while self.pos < self.n:
            ch = self.data[self.pos]
            if ch in WHITESPACE or ch in DELIMITERS:
                break
            self.pos += 1
        return self.data[start : self.pos]

    def match_keyword(self, keyword):
        self.skip_ws()
        if self.data[self.pos : self.pos + len(keyword)] == keyword:
            self.pos += len(keyword)
            return True
        return False

    def expect_keyword(self, keyword):
        if not self.match_keyword(keyword):
            raise PdfError(PARSE_FAILED, "container", "expect " + keyword.decode("latin-1"))

    def parse_object(self):
        self.skip_ws()
        if self.pos >= self.n:
            raise PdfError(PARSE_FAILED, "container", "unexpected end of data")
        ch = self.data[self.pos]
        if ch == 0x2F:
            return self._parse_name()
        if ch == 0x28:
            return self._parse_literal_string()
        if ch == 0x3C:
            if self.data[self.pos : self.pos + 2] == b"<<":
                return self._parse_dict()
            return self._parse_hex_string()
        if ch == 0x5B:
            return self._parse_array()
        if self.data[self.pos : self.pos + 4] == b"true":
            self.pos += 4
            return True
        if self.data[self.pos : self.pos + 5] == b"false":
            self.pos += 5
            return False
        if self.data[self.pos : self.pos + 4] == b"null":
            self.pos += 4
            return None
        return self._parse_number_or_ref()

    def _parse_name(self):
        self.pos += 1
        out = bytearray()
        while self.pos < self.n:
            ch = self.data[self.pos]
            if ch in WHITESPACE or ch in DELIMITERS:
                break
            if ch == 0x23 and self.pos + 2 < self.n:
                try:
                    out.append(int(self.data[self.pos + 1 : self.pos + 3], 16))
                    self.pos += 3
                    continue
                except ValueError:
                    pass
            out.append(ch)
            self.pos += 1
        return Name(out.decode("latin-1"))

    def _parse_literal_string(self):
        self.pos += 1
        out = bytearray()
        depth = 1
        mapping = {
            0x6E: 0x0A, 0x72: 0x0D, 0x74: 0x09, 0x62: 0x08, 0x66: 0x0C,
            0x28: 0x28, 0x29: 0x29, 0x5C: 0x5C,
        }
        while self.pos < self.n:
            ch = self.data[self.pos]
            self.pos += 1
            if ch == 0x5C:
                if self.pos >= self.n:
                    break
                esc = self.data[self.pos]
                self.pos += 1
                if esc in mapping:
                    out.append(mapping[esc])
                elif 0x30 <= esc <= 0x37:
                    digits = bytes([esc])
                    for _ in range(2):
                        if self.pos < self.n and 0x30 <= self.data[self.pos] <= 0x37:
                            digits += bytes([self.data[self.pos]])
                            self.pos += 1
                        else:
                            break
                    out.append(int(digits, 8) & 0xFF)
                elif esc in (0x0A, 0x0D):
                    if esc == 0x0D and self.pos < self.n and self.data[self.pos] == 0x0A:
                        self.pos += 1
                else:
                    out.append(esc)
            elif ch == 0x28:
                depth += 1
                out.append(ch)
            elif ch == 0x29:
                depth -= 1
                if depth == 0:
                    break
                out.append(ch)
            else:
                out.append(ch)
        return bytes(out)

    def _parse_hex_string(self):
        self.pos += 1
        digits = bytearray()
        while self.pos < self.n and self.data[self.pos] != 0x3E:
            if self.data[self.pos] not in WHITESPACE:
                digits.append(self.data[self.pos])
            self.pos += 1
        self.pos += 1
        if len(digits) % 2:
            digits.append(0x30)
        try:
            return bytes.fromhex(digits.decode("ascii"))
        except (ValueError, UnicodeDecodeError):
            raise PdfError(PARSE_FAILED, "container", "bad hex string")

    def _parse_array(self):
        self.pos += 1
        out = []
        while True:
            self.skip_ws()
            if self.pos >= self.n:
                raise PdfError(PARSE_FAILED, "container", "unterminated array")
            if self.data[self.pos] == 0x5D:
                self.pos += 1
                break
            out.append(self.parse_object())
        return out

    def _parse_dict(self):
        self.pos += 2
        out = {}
        while True:
            self.skip_ws()
            if self.pos >= self.n:
                raise PdfError(PARSE_FAILED, "container", "unterminated dict")
            if self.data[self.pos : self.pos + 2] == b">>":
                self.pos += 2
                break
            key = self.parse_object()
            value = self.parse_object()
            out[str(key)] = value
        return out

    def _parse_number_or_ref(self):
        token = self._read_token()
        if not token:
            raise PdfError(PARSE_FAILED, "container", "unexpected token")
        try:
            if b"." in token:
                return float(token)
            number = int(token)
        except ValueError:
            raise PdfError(PARSE_FAILED, "container", "bad number: " + token.decode("latin-1"))
        save = self.pos
        self.skip_ws()
        gen_token = self._read_token()
        if gen_token.isdigit():
            save2 = self.pos
            self.skip_ws()
            ref_token = self._read_token()
            if ref_token == b"R":
                return Ref(number, int(gen_token))
            self.pos = save2
        self.pos = save
        return number

    def read_stream(self, length):
        if self.data[self.pos : self.pos + 2] == b"\r\n":
            self.pos += 2
        elif self.pos < self.n and self.data[self.pos] in b"\r\n":
            self.pos += 1
        if isinstance(length, int) and length >= 0:
            start = self.pos
            end = start + length
            if end <= self.n:
                self.pos = end
                return self.data[start:end]
        end = self.data.find(b"endstream", self.pos)
        if end == -1:
            end = self.n
        raw = self.data[self.pos:end]
        return raw.rstrip(b"\r\n")


def parse_object(data, pos=0):
    return Lexer(data, pos).parse_object()


def parse_indirect_object(data, offset):
    lexer = Lexer(data, offset)
    lexer.skip_ws()
    num_token = lexer._read_token()
    gen_token = lexer._read_token()
    try:
        num = int(num_token)
        gen = int(gen_token)
    except ValueError:
        raise PdfError(PARSE_FAILED, "container", "bad indirect header")
    lexer.expect_keyword(b"obj")
    obj = lexer.parse_object()
    stream = None
    lexer.skip_ws()
    if isinstance(obj, dict) and lexer.data[lexer.pos : lexer.pos + 6] == b"stream":
        lexer.pos += 6
        stream = lexer.read_stream(obj.get("Length"))
    return num, gen, obj, stream