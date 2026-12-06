"""JSON 读写、格式版本与读修复。"""

import json
import os
import shutil

from .. import clock, logger
from . import paths
from .atomic import atomic_write_bytes

FORMAT_VERSION = 1


def _quarantine(base, path):
    try:
        target_dir = os.path.join(base, "quarantine", clock.now_iso().replace(":", ""))
        os.makedirs(target_dir, exist_ok=True)
        shutil.move(path, os.path.join(target_dir, os.path.basename(path)))
        logger.get_logger().warning("json quarantined: %s", os.path.basename(path))
    except OSError:
        logger.get_logger().warning("json quarantine failed: %s", os.path.basename(path))


def read_json(rel, default=None, base=None):
    root = base or paths.data_dir()
    path = paths.resolve_in(root, rel)
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        _quarantine(root, path)
        return default


def write_json(rel, obj, base=None):
    root = base or paths.data_dir()
    path = paths.resolve_in(root, rel)
    payload = obj
    if isinstance(obj, dict) and "format_version" not in obj:
        payload = dict(obj)
        payload["format_version"] = FORMAT_VERSION
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return atomic_write_bytes(path, data)


def ensure_format_version(obj):
    if isinstance(obj, dict) and "format_version" not in obj:
        obj = dict(obj)
        obj["format_version"] = FORMAT_VERSION
    return obj