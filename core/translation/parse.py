"""模型返回解析与三层校验：L1 语法、L2 结构、L3 内容保真。"""

import json
import re

from ..lang import LANG_ZH
from .text import chars, numeric_tokens

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_SQUASH_RE = re.compile(r"[\W_]+", re.UNICODE)
_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)
MIN_RATIO = 0.15
MAX_RATIO = 4.0
MIN_CJK_RATIO = 0.2


class ParseError(ValueError):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def parse_batch(raw, expected_ids):
    text = str(raw or "").strip()
    fenced = _FENCE_RE.match(text)
    if fenced:
        text = fenced.group(1).strip()
    try:
        data = json.loads(text)
    except ValueError:
        raise ParseError("syntax")
    if not isinstance(data, list):
        raise ParseError("structure")
    output = {}
    for item in data:
        if not isinstance(item, dict):
            raise ParseError("structure")
        item_id = item.get("id")
        value = item.get("text")
        if isinstance(item_id, bool) or not isinstance(item_id, int):
            raise ParseError("structure")
        if not isinstance(value, str):
            raise ParseError("structure")
        output[item_id] = value
    expected = set(int(item) for item in expected_ids or [])
    if set(output) != expected:
        raise ParseError("structure")
    return output


def _squash(text):
    return _SQUASH_RE.sub("", str(text or "").lower())


def validate_item(source, translated, src_lang):
    value = str(translated or "").strip()
    if not value:
        return False, "empty"
    if src_lang != LANG_ZH:
        if _squash(value) == _squash(source):
            return False, "echo"
        visible = re.sub(r"\s+", "", value)
        if visible:
            cjk = len(_CJK_RE.findall(value))
            if cjk / float(len(visible)) < MIN_CJK_RATIO:
                return False, "lang_mismatch"
    if set(numeric_tokens(value)) != set(numeric_tokens(source)):
        return False, "numeric_mismatch"
    ratio = chars(value) / float(max(1, chars(str(source or "").strip())))
    if ratio < MIN_RATIO or ratio > MAX_RATIO:
        return False, "ratio"
    return True, None