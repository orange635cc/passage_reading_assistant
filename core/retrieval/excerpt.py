"""句界对齐摘录截取。"""

_SENTENCE_MARKS = "。！？；.!?;"


def _align_end(text, end):
    for index in range(end, max(0, end - 40), -1):
        if text[index - 1 : index] in _SENTENCE_MARKS:
            return index
    return end


def clip(paragraph, term, max_chars=200):
    text = paragraph or ""
    if len(text) <= max_chars:
        return text
    index = text.find(term) if term else -1
    if index < 0:
        end = _align_end(text, max_chars)
        return text[:end]
    start = max(0, index - max_chars // 2)
    end = min(len(text), start + max_chars)
    end = _align_end(text, end)
    if end - start < max_chars // 2:
        end = min(len(text), start + max_chars)
    return text[start:end]


def count_quotes(quotes):
    return sum(len(quote or "") for quote in quotes)