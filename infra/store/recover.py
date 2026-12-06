"""启动自愈：清理临时文件、恢复备份、修复中断与半行。"""

import json
import os
import shutil

from .. import logger
from . import paths, jsonl, quota

_STAGING = ".staging"


def recover(data_dir):
    root = os.path.abspath(os.fspath(data_dir))
    paths.set_data_dir(root)
    _remove_tmp_and_staging(root)
    _restore_baks(root)
    _mark_interrupted(root)
    _repair_jsonl(root)
    try:
        quota.refresh()
    except OSError:
        pass
    return True


def _remove_tmp_and_staging(root):
    for dir_path, dirs, files in os.walk(root):
        if _STAGING in dirs:
            try:
                shutil.rmtree(os.path.join(dir_path, _STAGING))
            except OSError:
                pass
            dirs.remove(_STAGING)
        for name in files:
            if name.endswith(".tmp"):
                try:
                    os.remove(os.path.join(dir_path, name))
                except OSError:
                    pass


def _restore_baks(root):
    baks = []
    for dir_path, _dirs, files in os.walk(root):
        for name in files:
            if name.endswith(".bak"):
                baks.append(os.path.join(dir_path, name))
    for bak in baks:
        target = bak[: -len(".bak")]
        if not os.path.exists(target):
            try:
                os.replace(bak, target)
                logger.get_logger().warning("restored from bak: %s", os.path.basename(target))
            except OSError:
                pass
        else:
            try:
                os.remove(bak)
            except OSError:
                pass


def _mark_interrupted(root):
    batches_root = os.path.join(root, "batches")
    if not os.path.isdir(batches_root):
        return
    for bid in os.listdir(batches_root):
        papers_root = os.path.join(batches_root, bid, "papers")
        if not os.path.isdir(papers_root):
            continue
        for pid in os.listdir(papers_root):
            progress_path = os.path.join(papers_root, pid, "progress.json")
            if not os.path.exists(progress_path):
                continue
            try:
                with open(progress_path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                continue
            if data.get("status") == "parsing":
                data["status"] = "interrupted"
                data["note"] = "上次解析被中断，可继续解析"
                try:
                    from .atomic import atomic_write_bytes

                    atomic_write_bytes(
                        progress_path,
                        json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
                    )
                except OSError:
                    pass


def _repair_jsonl(root):
    for dir_path, _dirs, files in os.walk(root):
        for name in files:
            if name.endswith(".jsonl"):
                try:
                    jsonl.repair_tail(os.path.join(dir_path, name))
                except OSError:
                    pass