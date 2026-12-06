"""语言判定：提问主语言、论文主语言与段落语言。"""

LANG_ZH = "zh"
LANG_EN = "en"
LANG_MIXED = "mixed"
LANG_OTHER = "other"
LANG_UNDETERMINED = "undetermined"

_ANSWER_EN_ZH = ("用英文回答", "用英文作答", "以英文作答", "以英文回复", "英文回复", "用英语回答")
_ANSWER_EN_EN = ("answer in english", "in english please", "reply in english", "respond in english")
_REFUSE_TRANSLATION = ("全文翻译", "整篇翻译", "整节翻译", "整篇论文翻译", "整章节翻译", "大段原文翻译")


def _counts(text):
    cjk = 0
    latin = 0
    for char in text:
        code = ord(char)
        if 0x4E00 <= code <= 0x9FFF or 0x3400 <= code <= 0x4DBF:
            cjk += 1
        elif "a" <= char <= "z" or "A" <= char <= "Z":
            latin += 1
    return cjk, latin


def _ratio(cjk, latin):
    total = cjk + latin
    if not total:
        return None
    return cjk / total


def _is_anchor_only(raw, cjk, latin):
    if cjk or not latin:
        return False
    stripped = raw.strip()
    if not stripped or any(char.isspace() for char in stripped):
        return False
    letters = [char for char in stripped if char.isascii() and char.isalpha()]
    if len(letters) > 6:
        return False
    has_digit = any(char.isdigit() for char in stripped)
    all_upper = bool(letters) and all(char.isupper() for char in letters)
    return has_digit or all_upper


def detect_lang(text):
    raw = text or ""
    lowered = raw.lower()
    overridden = any(phrase in raw for phrase in _ANSWER_EN_ZH) or any(
        phrase in lowered for phrase in _ANSWER_EN_EN
    )
    refuse = any(phrase in raw for phrase in _REFUSE_TRANSLATION)
    cjk, latin = _counts(raw)
    ratio = _ratio(cjk, latin)
    mixed = False
    if ratio is None or _is_anchor_only(raw, cjk, latin):
        q_lang = LANG_UNDETERMINED
    elif ratio >= 0.7:
        q_lang = LANG_ZH
    elif ratio <= 0.3:
        q_lang = LANG_EN
    else:
        mixed = True
        if abs(2.0 * ratio - 1.0) <= 0.10:
            q_lang = LANG_ZH
        else:
            q_lang = LANG_ZH if ratio > 0.5 else LANG_EN
    if overridden:
        answer_lang = LANG_EN
    elif q_lang == LANG_UNDETERMINED:
        answer_lang = LANG_ZH
    else:
        answer_lang = q_lang
    return {
        "q_lang": q_lang,
        "answer_lang": answer_lang,
        "is_mixed": mixed,
        "overridden": overridden,
        "refuse_translation": refuse,
        "cjk_chars": cjk,
        "latin_chars": latin,
    }


def detect_paragraph_lang(text):
    cjk, latin = _counts(text or "")
    ratio = _ratio(cjk, latin)
    if ratio is None:
        return LANG_OTHER
    if ratio >= 0.7:
        return LANG_ZH
    if ratio <= 0.3:
        return LANG_EN
    if abs(2.0 * ratio - 1.0) <= 0.10:
        return LANG_MIXED
    return LANG_ZH if ratio > 0.5 else LANG_EN


def _sample_texts(paragraphs, page_count=None, limit=20000):
    if not paragraphs:
        return []
    pages = {}
    for item in paragraphs:
        page = int(item.get("page") or 1)
        pages.setdefault(page, []).append(item.get("text") or "")
    ordered = sorted(pages)
    first = ordered[0]
    picks = list(pages[first][:3])
    for page in ordered:
        if page != first and (page - first) % 20 == 0:
            picks.extend(pages[page][:1])
    last = ordered[-1]
    if last != first:
        picks.extend(pages[last][:1])
    output = []
    total = 0
    for text in picks:
        if not text:
            continue
        if total + len(text) > limit:
            break
        output.append(text)
        total += len(text)
    return output


def detect_paper_language(paragraphs, page_count=None):
    samples = _sample_texts(paragraphs, page_count)
    cjk, latin = _counts("".join(samples))
    ratio = _ratio(cjk, latin)
    if ratio is None:
        return LANG_OTHER
    if 0.30 <= ratio <= 0.70 and abs(2.0 * ratio - 1.0) <= 0.10:
        return LANG_MIXED
    if cjk and cjk >= latin:
        return LANG_ZH
    if latin:
        return LANG_EN
    return LANG_OTHER