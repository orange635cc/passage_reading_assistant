"""译文提示词与贪心分段：纯函数，不读文件、不访问网络。"""

import json

from . import LIMITS
from .text import chars

SYSTEM_PROMPT = (
    "你是英文学术论文的中文翻译器。严格遵守以下规则：\n"
    "1. 只输出译文，不解释、不加前后缀、不使用 Markdown。\n"
    "2. 严格按输入编号顺序返回 JSON 数组，每个元素含 id 与 text，id 必须与输入一致。\n"
    "3. 逐条独立翻译，禁止跨条合并或拆分，返回条目数必须与输入完全相等。\n"
    "4. 保留原文中的数字、单位、符号、公式片段与引用编号，不得改写。\n"
    "5. 不增删信息，不做总结、不扩写、不润色原意。\n"
    "6. 无法确定中文术语时保留英文原词，不要臆造。"
)

SEGMENT_MAX_ITEMS = 20


def _size(item):
    if item.get("char_count") is not None:
        return int(item["char_count"])
    return chars(item.get("text", ""))


def build_segments(items, max_chars=None):
    limit = int(max_chars if max_chars is not None else LIMITS["segment_chars"])
    ordered = sorted(items or [], key=lambda item: int(item.get("order", 0)))
    segments = []
    current = []
    current_chars = 0
    for item in ordered:
        size = _size(item)
        if size > LIMITS["request_chars"]:
            continue
        if current and (
            current_chars + size > limit or len(current) >= SEGMENT_MAX_ITEMS
        ):
            segments.append(current)
            current = []
            current_chars = 0
        current.append(item)
        current_chars += size
        if current_chars > limit or len(current) >= SEGMENT_MAX_ITEMS:
            segments.append(current)
            current = []
            current_chars = 0
    if current:
        segments.append(current)
    return segments


def build_messages(items, src_lang, dst_lang):
    payload = {
        "src_lang": str(src_lang or ""),
        "dst_lang": str(dst_lang or ""),
        "items": [
            {"id": int(item["id"]), "text": str(item.get("text") or "")}
            for item in items or []
        ],
    }
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]