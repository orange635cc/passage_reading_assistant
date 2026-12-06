"""文本层判定与乱码率检测。"""


def printable_ratio(text):
    if not text:
        return 0.0
    printable = sum(1 for char in text if char.isprintable() or char in "\n\t")
    return printable / float(len(text))


def garbled_ratio(text):
    if not text:
        return 1.0
    bad = 0
    for char in text:
        code = ord(char)
        if char == "\uFFFD":
            bad += 1
        elif 0xE000 <= code <= 0xF8FF:
            bad += 1
        elif code < 32 and char not in "\n\t\r":
            bad += 1
    return bad / float(len(text))


def has_text_layer(paragraphs):
    if not paragraphs:
        return False
    total = sum(len(paragraph.get("text", "")) for paragraph in paragraphs)
    return total >= 20