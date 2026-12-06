"""PDF 原文存储服务（r16，AR-86）。

唯一新增业务写入点：`--data-dir` 运行期工作区下的
`batches/<bid>/papers/<pid>/source.pdf`。
本模块只读写该文件，不写既有素材、`config/*.json`、用户原文件或素材目录，
所有路径经 `paths.paper_dir` 与 `paths.resolve_in` 沙箱。

- 不新建 `source.json`；元数据随 `meta.json` 的 `source_pdf` 字段承载。
- 关闭 `SOURCE_PDF_STORE_ENABLED`（代码级常量）即停止新增落盘，已落原文仍可读。
"""

import datetime
import hashlib
import os

from infra import clock
from infra.errors import AppError
from infra.store import paths, quota
from infra.store.atomic import atomic_write_bytes


SOURCE_PDF_STORE_ENABLED = True
SOURCE_FILENAME = "source.pdf"
MAX_SOURCE_BYTES = 50 * 1024 * 1024
_PDF_MAGIC = b"%PDF-"


def _source_path(bid, pid):
    paths.check_batch_id(bid)
    paths.check_paper_id(pid)
    return os.path.join(paths.paper_dir(bid, pid), SOURCE_FILENAME)


def _validate(data):
    if not isinstance(data, (bytes, bytearray)):
        raise AppError("E_FILE_TYPE", detail="原文必须为字节")
    data = bytes(data)
    if len(data) > MAX_SOURCE_BYTES:
        raise AppError("E_FILE_SIZE", detail="原文超过 50 MB")
    if data[:5] != _PDF_MAGIC:
        raise AppError("E_FILE_TYPE", detail="原文魔数不是 PDF")
    return data


def _saved_at(path):
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    return datetime.datetime.fromtimestamp(mtime).isoformat(timespec="seconds")


def save_source(bid, pid, data, sha256=None):
    """原子保存原文；返回受控元数据（不含路径/文件名）。"""
    if not SOURCE_PDF_STORE_ENABLED:
        return {"available": False, "bytes": 0, "sha256": sha256 or "", "saved_at": None}
    data = _validate(data)
    if sha256 is None:
        sha256 = hashlib.sha256(data).hexdigest()
    target = _source_path(bid, pid)
    quota.precheck(len(data), bid)
    atomic_write_bytes(target, data)
    quota.invalidate()
    return {
        "available": True,
        "bytes": len(data),
        "sha256": sha256,
        "saved_at": clock.now_iso(),
        "format_version": 1,
    }


def read_source(bid, pid):
    """校验存在/魔数/大小后返回原字节。"""
    target = _source_path(bid, pid)
    if not os.path.isfile(target):
        raise AppError("E_NOT_FOUND", detail="原文不存在")
    if os.path.getsize(target) > MAX_SOURCE_BYTES:
        raise AppError("E_FILE_TYPE", detail="原文超过 50 MB")
    try:
        with open(target, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        raise AppError("E_NOT_FOUND", detail="原文不可读") from exc
    if data[:5] != _PDF_MAGIC:
        raise AppError("E_FILE_TYPE", detail="原文魔数不是 PDF")
    return data


def has_source(bid, pid):
    """以文件存在 + 魔数判定原文可用（不信任 meta 缓存）。"""
    target = _source_path(bid, pid)
    if not os.path.isfile(target):
        return False
    try:
        with open(target, "rb") as handle:
            return handle.read(5) == _PDF_MAGIC
    except OSError:
        return False


def remove_source(bid, pid):
    target = _source_path(bid, pid)
    try:
        os.remove(target)
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise AppError("E_WRITE_FAILED", detail=str(exc)) from exc
    return True


def source_meta(bid, pid):
    """只返回 {available, bytes, saved_at}，不含路径/文件名。"""
    target = _source_path(bid, pid)
    if not has_source(bid, pid):
        return {"available": False, "bytes": 0, "saved_at": None}
    try:
        size = os.path.getsize(target)
    except OSError:
        size = 0
    return {"available": True, "bytes": size, "saved_at": _saved_at(target)}