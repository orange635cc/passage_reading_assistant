"""内容流文本指令解析。"""

from .lexer import Lexer


def tokenize_content(data):
    lexer = Lexer(data)
    operands = []
    while True:
        lexer.skip_ws()
        if lexer.pos >= lexer.n:
            break
        ch = lexer.data[lexer.pos]
        is_object = (
            ch in b"([/<"
            or ch in b"+-."
            or 0x30 <= ch <= 0x39
            or lexer.data[lexer.pos : lexer.pos + 4] in (b"true", b"null")
            or lexer.data[lexer.pos : lexer.pos + 5] == b"false"
        )
        if is_object:
            try:
                operands.append(lexer.parse_object())
                continue
            except Exception:  # noqa: BLE001
                pass
        token = lexer._read_token()
        if not token:
            lexer.pos += 1
            continue
        yield token.decode("latin-1"), operands
        operands = []


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def iter_text_spans(data):
    """输出 (bytes, x, y, font, effective_size)。

    effective_size 为 Tf 字号乘以 Tm 文本矩阵的纵向缩放系数（T180 实测
    修正）：SAGE 等文档以 Tf 1 + Tm [s 0 0 s x y] 表达实际字号，忽略
    缩放会使 size 严重失真（行容差、span 宽度估算、空格判定全链失效）。
    Tm 为单位矩阵（既有合成样本）时缩放系数为 1，行为不变。
    """
    x = y = 0.0
    leading = 0.0
    font = None
    base_size = 12.0
    scale = 1.0
    for operator, args in tokenize_content(data):
        if operator == "BT":
            x = y = 0.0
        elif operator == "Tf" and len(args) >= 2:
            font = str(args[0])
            base_size = _number(args[1], base_size)
        elif operator == "TL" and args:
            leading = _number(args[0], leading)
        elif operator in ("Td", "TD") and len(args) >= 2:
            x += _number(args[0]) * scale
            y += _number(args[1]) * scale
            if operator == "TD":
                leading = -_number(args[1], 0.0)
        elif operator == "Tm" and len(args) >= 6:
            x = _number(args[4])
            y = _number(args[5])
            matrix_d = _number(args[3], 1.0)
            matrix_a = _number(args[0], 1.0)
            scale = max(abs(matrix_d), abs(matrix_a), 1e-6) or 1.0
        elif operator == "T*":
            y -= leading * scale
        else:
            pass
        size = base_size * scale
        if operator == "Tj" and args:
            span = args[-1]
            if isinstance(span, bytes):
                yield span, x, y, font, size
        elif operator == "TJ" and args and isinstance(args[-1], list):
            pieces = []
            for item in args[-1]:
                if isinstance(item, bytes):
                    pieces.append(item)
                elif isinstance(item, (int, float)) and item < -120:
                    pieces.append(b" ")
            if pieces:
                yield b"".join(pieces), x, y, font, size
        elif operator in ("'", '"') and args:
            span = args[-1]
            if isinstance(span, bytes):
                yield span, x, y, font, size