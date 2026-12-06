"""容量统计、阈值与入库前预检。"""

import os
import shutil
import time

from . import paths
from ..errors import AppError

LIMIT_BYTES = 2 * 1024 * 1024 * 1024
BATCH_LIMIT_BYTES = 300 * 1024 * 1024
CACHE_TTL = 30.0
_WARN = 0.80
_BLOCKED = 0.95

_CACHE = {"ts": 0.0, "total": 0, "by_batch": {}, "logs": 0, "quarantine": 0}


def _scan(root):
    total = 0
    logs = 0
    quarantine = 0
    by_batch = {}
    for dir_path, _dirs, files in os.walk(root):
        for name in files:
            full = os.path.join(dir_path, name)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            total += size
            rel = os.path.relpath(full, root).replace("\\", "/")
            parts = rel.split("/")
            if parts and parts[0] == "logs":
                logs += size
            elif parts and parts[0] == "quarantine":
                quarantine += size
            elif len(parts) >= 3 and parts[0] == "batches":
                bid = parts[1]
                info = by_batch.setdefault(bid, {"batch_id": bid, "bytes": 0, "paper_count": 0})
                info["bytes"] += size
                if len(parts) >= 5 and parts[2] == "papers" and parts[3].startswith("P"):
                    info["_papers"] = info.get("_papers", set())
                    info["_papers"].add(parts[3])
    for info in by_batch.values():
        info["paper_count"] = len(info.get("_papers", ()))
        info.pop("_papers", None)
    return total, by_batch, logs, quarantine


def refresh():
    root = paths.data_dir()
    total, by_batch, logs, quarantine = _scan(root)
    _CACHE.update(
        {"ts": time.time(), "total": total, "by_batch": by_batch, "logs": logs, "quarantine": quarantine}
    )
    return total


def invalidate():
    _CACHE["ts"] = 0.0


def usage(force=False):
    if force or _CACHE["ts"] == 0.0 or (time.time() - _CACHE["ts"]) >= CACHE_TTL:
        return refresh()
    return _CACHE["total"]


def by_batch():
    usage()
    return list(_CACHE["by_batch"].values())


def logs_bytes():
    usage()
    return _CACHE["logs"]


def quarantine_bytes():
    usage()
    return _CACHE["quarantine"]


def disk_free():
    try:
        return shutil.disk_usage(paths.data_dir()).free
    except OSError:
        return 0


def ratio():
    return usage() / float(LIMIT_BYTES)


def level():
    value = ratio()
    if value >= _BLOCKED:
        return "blocked"
    if value >= _WARN:
        return "warn"
    return "normal"


def batch_bytes(bid):
    usage()
    info = _CACHE["by_batch"].get(bid)
    return info["bytes"] if info else 0


def precheck(required_bytes, bid=None):
    used = usage()
    if used + required_bytes > LIMIT_BYTES:
        raise AppError(
            "E_STORAGE_QUOTA",
            detail={"used": used, "required": required_bytes, "limit": LIMIT_BYTES},
        )
    if bid and batch_bytes(bid) + required_bytes > BATCH_LIMIT_BYTES:
        raise AppError(
            "E_STORAGE_QUOTA",
            detail={"batch": bid, "limit": BATCH_LIMIT_BYTES, "required": required_bytes},
        )
    free = disk_free()
    if free < required_bytes + 5 * 1024 * 1024:
        raise AppError(
            "E_DISK_FULL", detail={"free": free, "required": required_bytes}
        )