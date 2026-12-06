"""词条双向最长匹配。"""

import re

_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_EN_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-]*")


def normalize_key(text):
    if not text:
        return ""
    return re.sub(r"\s+", "", str(text)).lower()


def _entries(snapshot):
    if isinstance(snapshot, dict):
        return snapshot.get("entries") or []
    return snapshot or []


def _index(entries):
    zh_map = {}
    en_map = {}
    for entry in entries:
        zh_key = normalize_key(entry.get("zh", ""))
        if zh_key:
            zh_map.setdefault(zh_key, entry)
        for word in entry.get("en") or []:
            key = normalize_key(word)
            if key:
                en_map.setdefault(key, entry)
    return zh_map, en_map


def match(question, snapshot):
    text = question or ""
    if not text.strip():
        return []
    entries = _entries(snapshot)
    zh_map, en_map = _index(entries)
    best = {}

    def add(entry, direction, matched, position):
        entry_id = entry.get("entry_id")
        current = best.get(entry_id)
        if current is None or len(matched) > len(current["matched_text"]):
            best[entry_id] = {
                "entry_id": entry_id,
                "source": entry.get("source"),
                "direction": direction,
                "matched_text": matched,
                "zh": entry.get("zh"),
                "en": list(entry.get("en") or []),
                "position": position,
            }

    for block in _CJK_RE.findall(text):
        offset = text.find(block)
        for size in range(min(8, len(block)), 1, -1):
            for start in range(0, len(block) - size + 1):
                chunk = block[start : start + size]
                entry = zh_map.get(chunk)
                if entry is not None:
                    add(entry, "zh2en", chunk, offset + start)

    words = _EN_RE.findall(text)
    positions = [found.start() for found in _EN_RE.finditer(text)]
    for size in range(min(4, len(words)), 0, -1):
        for start in range(0, len(words) - size + 1):
            phrase = " ".join(words[start : start + size])
            entry = en_map.get(normalize_key(phrase))
            if entry is not None:
                add(entry, "en2zh", phrase, positions[start])

    return sorted(best.values(), key=lambda item: item["position"])