"""译文文本处理：归一化、内容哈希、源语言判定、数值集合与字数。"""

import hashlib
import re
import unicodedata

from ..lang import LANG_EN, LANG_MIXED, LANG_UNDETERMINED, LANG_ZH

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)
_SPACE_RE = re.compile(r"\s+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?%|\d+(?:\.\d+)?")
MIN_CHARS = 4


def normalize_source(text):
    value = unicodedata.normalize("NFKC", str(text or ""))
    value = value.translate(_ZERO_WIDTH)
    return _SPACE_RE.sub(" ", value).strip()


def text_hash(text):
    digest = hashlib.sha256(normalize_source(text).encode("utf-8")).hexdigest()
    return "sha256:" + digest


def bucket_of(text_hash_value):
    value = str(text_hash_value or "")
    if value.startswith("sha256:"):
        value = value[len("sha256:"):]
    value = value.lower()
    if len(value) < 2 or any(ch not in "0123456789abcdef" for ch in value[:2]):
        raise ValueError("invalid text_hash: " + str(text_hash_value))
    return value[:2]


def chars(text):
    return len(str(text or ""))


def detect_source_lang(text):
    value = str(text or "")
    cjk = len(_CJK_RE.findall(value))
    latin = len(_LATIN_RE.findall(value))
    if cjk == 0 and latin == 0:
        return LANG_UNDETERMINED
    if cjk >= latin * 2:
        return LANG_ZH
    if latin >= cjk * 2:
        return LANG_EN
    return LANG_MIXED


def should_translate(text, lang=None):
    value = str(text or "")
    if not value.strip():
        return False
    detected = lang or detect_source_lang(value)
    if detected in (LANG_ZH, LANG_UNDETERMINED):
        return False
    if len(_LATIN_RE.findall(value)) < MIN_CHARS:
        return False
    return True


def numeric_tokens(text):
    return tuple(dict.fromkeys(_NUMBER_RE.findall(str(text or ""))))