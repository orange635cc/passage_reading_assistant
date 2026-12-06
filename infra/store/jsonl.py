"""JSONL 分片追加与末行修复。"""

import json
import os

from .atomic import atomic_write_bytes


def append_line(path, obj):
    payload = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())


def read_all(path):
    return read_shard(path, 0, None)


def read_shard(path, offset=0, limit=None):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, "r", encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if index < offset:
                continue
            if limit is not None and len(out) >= limit:
                break
            text = line.strip()
            if not text:
                continue
            try:
                out.append(json.loads(text))
            except ValueError:
                continue
    return out


def repair_tail(path):
    if not os.path.exists(path):
        return False
    with open(path, "rb") as handle:
        data = handle.read()
    if not data:
        return False
    lines = data.split(b"\n")
    valid_end = 0
    changed = False
    for index, raw in enumerate(lines):
        last = index == len(lines) - 1
        if last and raw == b"":
            break
        try:
            json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            changed = True
            break
        valid_end += len(raw) + 1
    if not changed:
        return False
    atomic_write_bytes(path, data[:valid_end])
    return True