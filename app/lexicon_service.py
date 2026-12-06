"""用户术语表：持久化、校验、上限、版本与变更留痕。"""

import json
import os

from core.lexicon import builtin
from core.lexicon.matcher import normalize_key
from infra import clock
from infra.errors import AppError
from infra.store import atomic, jsonl, paths
from infra.writer import WRITER

from . import repo

BUILTIN_MAX = 2000
USER_MAX = 2000
SIDE_CHARS = 40
EN_MAX = 8
CHANGE_KEEP = 5000

_CACHE = {"signature": None, "snapshot": None}
_BUILTIN_KEYS = None


def _path():
    return os.path.join(paths.data_dir(), "config", "lexicon.json")


def _changes_path():
    return os.path.join(paths.data_dir(), "config", "lexicon-changes.jsonl")


def _default():
    return {"format_version": 1, "version": 0, "next_seq": 0, "entries": [], "updated_at": None}


def _load():
    data = repo.read_json_abs(_path())
    if not isinstance(data, dict) or int(data.get("format_version", 0)) != 1:
        return _default()
    data.setdefault("entries", [])
    data.setdefault("next_seq", len(data.get("entries") or []))
    data.setdefault("version", 0)
    return data


def _write(data):
    os.makedirs(os.path.dirname(_path()), exist_ok=True)
    data["updated_at"] = clock.now_iso()
    repo.write_json_abs(_path(), data)


def _has_cjk(text):
    return any("\u4e00" <= char <= "\u9fff" for char in text)


def _clean_en(value):
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _validate(zh, en):
    zh = (zh or "").strip() if isinstance(zh, str) else ""
    en_list = _clean_en(en)
    if not zh or not en_list:
        raise AppError("E_FIELD_INVALID", detail={"sub": "LEXICON_EMPTY"})
    if (
        len(zh) > SIDE_CHARS
        or len(en_list) > EN_MAX
        or any(len(item) > SIDE_CHARS for item in en_list)
    ):
        raise AppError("E_FIELD_INVALID", detail={"sub": "LEXICON_LEN"})
    if not _has_cjk(zh) or any(_has_cjk(item) for item in en_list):
        raise AppError("E_FIELD_INVALID", detail={"sub": "LEXICON_LANG_PAIR"})
    return zh, en_list


def _builtin_keys():
    global _BUILTIN_KEYS
    if _BUILTIN_KEYS is None:
        _BUILTIN_KEYS = {normalize_key(entry["zh"]) for entry in builtin.BUILTIN_ENTRIES}
    return _BUILTIN_KEYS


def _public(entry):
    item = dict(entry)
    item["en"] = list(item.get("en") or [])
    item.setdefault("source", "user")
    item.setdefault("note", "")
    return item


def _limits():
    return {
        "builtin_max": BUILTIN_MAX,
        "user_max": USER_MAX,
        "side_chars": SIDE_CHARS,
        "en_max": EN_MAX,
    }


def snapshot():
    data = _load()
    signature = (int(data.get("version") or 0), len(data.get("entries") or []))
    if _CACHE["signature"] == signature and _CACHE["snapshot"] is not None:
        return _CACHE["snapshot"]
    entries = list(builtin.BUILTIN_ENTRIES) + list(data.get("entries") or [])
    result = {
        "entries": entries,
        "version": int(data.get("version") or 0),
        "builtin": len(builtin.BUILTIN_ENTRIES),
        "user": len(data.get("entries") or []),
    }
    _CACHE["signature"] = signature
    _CACHE["snapshot"] = result
    return result


def stats():
    snap = snapshot()
    return {
        "total": snap["builtin"] + snap["user"],
        "builtin": snap["builtin"],
        "user": snap["user"],
        "version": snap["version"],
    }


def list_entries(source=None, q=None, limit=50, offset=0):
    if source not in (None, "", "builtin", "user", "paper"):
        raise AppError("E_FIELD_INVALID", detail="source 只能为 builtin/user/paper")
    limit = max(1, min(int(limit or 50), 200))
    offset = max(0, int(offset or 0))
    data = _load()
    items = []
    if source in (None, "", "builtin"):
        items.extend(_public(entry) for entry in builtin.BUILTIN_ENTRIES)
    if source in (None, "", "user"):
        items.extend(_public(entry) for entry in data.get("entries") or [])
    keyword = normalize_key(q) if q else ""
    if keyword:
        items = [
            item
            for item in items
            if keyword in normalize_key(item.get("zh", ""))
            or any(keyword in normalize_key(word) for word in item.get("en") or [])
        ]
    total = len(items)
    by_source = {"builtin": 0, "user": 0, "paper": 0}
    for item in items:
        name = item.get("source", "user")
        by_source[name] = by_source.get(name, 0) + 1
    keys = _builtin_keys()
    conflict_hint = [
        entry["entry_id"]
        for entry in data.get("entries") or []
        if normalize_key(entry.get("zh", "")) in keys
    ]
    return {
        "items": items[offset : offset + limit],
        "total": total,
        "by_source": by_source,
        "version": int(data.get("version") or 0),
        "limits": _limits(),
        "conflict_hint": conflict_hint,
    }


def _result(entry, version):
    return {"entry_id": entry.get("entry_id"), "version": version, "applied": "next_question"}


def _append_change(action, before, after, actor="user"):
    entry = after or before or {}
    record = {
        "type": "lexicon_change",
        "entry_id": entry.get("entry_id"),
        "action": action,
        "source": entry.get("source") or "user",
        "before": before,
        "after": after,
        "occurred_at": clock.now_iso(),
        "actor": actor,
        "request_id": None,
    }
    jsonl.append_line(_changes_path(), record)
    _trim_changes()


def _trim_changes():
    path = _changes_path()
    items = jsonl.read_all(path)
    if len(items) <= CHANGE_KEEP:
        return
    kept = items[-CHANGE_KEEP:]
    payload = "".join(
        json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n"
        for item in kept
    ).encode("utf-8")
    atomic.atomic_write_bytes(path, payload)


def create_entry(zh, en, note=None):
    zh, en_list = _validate(zh, en)

    def mutate():
        data = _load()
        key = normalize_key(zh)
        existing = next(
            (entry for entry in data["entries"] if normalize_key(entry.get("zh", "")) == key),
            None,
        )
        if existing is not None:
            merged = sorted(set(existing.get("en") or []) | set(en_list))
            if len(merged) > EN_MAX:
                raise AppError("E_FIELD_INVALID", detail={"sub": "LEXICON_LEN"})
            before = dict(existing, en=list(existing.get("en") or []))
            existing["en"] = merged
            if note is not None:
                existing["note"] = str(note)[:200]
            existing["updated_at"] = clock.now_iso()
            data["version"] = int(data.get("version") or 0) + 1
            _write(data)
            _append_change("update", before, dict(existing))
            return _result(existing, data["version"])
        if len(data.get("entries") or []) >= USER_MAX:
            raise AppError("E_FIELD_INVALID", detail={"sub": "LEXICON_FULL"})
        sequence = int(data.get("next_seq") or 0)
        now = clock.now_iso()
        entry = {
            "entry_id": "lx_" + format(sequence, "08x"),
            "zh": zh,
            "en": en_list,
            "source": "user",
            "domain": "user",
            "note": str(note)[:200] if note else "",
            "shadowed_builtin": key in _builtin_keys(),
            "created_at": now,
            "updated_at": now,
        }
        data["next_seq"] = sequence + 1
        data["entries"].append(entry)
        data["version"] = int(data.get("version") or 0) + 1
        _write(data)
        _append_change("create", None, dict(entry))
        return _result(entry, data["version"])

    return WRITER.run_sync(mutate)


def _find(data, entry_id):
    for entry in data.get("entries") or []:
        if entry.get("entry_id") == entry_id:
            return entry
    return None


def update_entry(entry_id, zh=None, en=None, note=None):
    def mutate():
        data = _load()
        entry = _find(data, entry_id)
        if entry is None:
            if any(item.get("entry_id") == entry_id for item in builtin.BUILTIN_ENTRIES):
                raise AppError("E_FIELD_INVALID", detail="内置词条只读")
            raise AppError("E_NOT_FOUND", detail="词条不存在")
        before = dict(entry, en=list(entry.get("en") or []))
        if zh is not None:
            new_zh, _ = _validate(zh, entry.get("en") or ["method"])
            key = normalize_key(new_zh)
            for other in data["entries"]:
                if other is not entry and normalize_key(other.get("zh", "")) == key:
                    raise AppError("E_FIELD_INVALID", detail={"sub": "LEXICON_CONFLICT"})
            entry["zh"] = new_zh
        if en is not None:
            _, en_list = _validate(entry.get("zh"), en)
            entry["en"] = en_list
        if note is not None:
            entry["note"] = str(note)[:200]
        entry["updated_at"] = clock.now_iso()
        data["version"] = int(data.get("version") or 0) + 1
        _write(data)
        _append_change("update", before, dict(entry))
        return _result(entry, data["version"])

    return WRITER.run_sync(mutate)


def delete_entry(entry_id, confirm=False):
    if not confirm:
        raise AppError("E_CONFIRM_REQUIRED", detail="删除词条需要 confirm:true")

    def mutate():
        data = _load()
        entry = _find(data, entry_id)
        if entry is None:
            if any(item.get("entry_id") == entry_id for item in builtin.BUILTIN_ENTRIES):
                raise AppError("E_FIELD_INVALID", detail="内置词条只读")
            raise AppError("E_NOT_FOUND", detail="词条不存在")
        before = dict(entry, en=list(entry.get("en") or []))
        data["entries"] = [item for item in data["entries"] if item is not entry]
        data["version"] = int(data.get("version") or 0) + 1
        _write(data)
        _append_change("delete", before, None)
        return {"entry_id": entry_id, "version": data["version"], "deleted": True}

    return WRITER.run_sync(mutate)


def bump_after_import(base_version=None):
    def mutate():
        data = _load()
        current = int(data.get("version") or 0)
        baseline = int(base_version or 0)
        data["version"] = max(current, baseline) + 1
        _write(data)
        _append_change("import", None, {"version": data["version"]}, actor="system")
        return {"version": data["version"]}

    return WRITER.run_sync(mutate)