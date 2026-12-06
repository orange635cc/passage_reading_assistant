"""原子写入：临时文件 + fsync + os.replace。"""

import os
import uuid

from ..errors import AppError


def _safe_remove(path):
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _tmp_name(path):
    return path + "." + uuid.uuid4().hex[:8] + ".tmp"


def _write_tmp(tmp, data):
    with open(tmp, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def atomic_write_bytes(path, data):
    target = os.path.abspath(os.fspath(path))
    directory = os.path.dirname(target) or "."
    os.makedirs(directory, exist_ok=True)
    tmp = _tmp_name(target)
    bak = target + ".bak"
    try:
        _write_tmp(tmp, data)
    except OSError as exc:
        _safe_remove(tmp)
        raise AppError("E_WRITE_FAILED", detail=str(exc))
    try:
        if os.path.exists(target):
            try:
                os.replace(target, bak)
            except OSError:
                pass
        os.replace(tmp, target)
    except OSError as exc:
        if os.path.exists(bak) and not os.path.exists(target):
            try:
                os.replace(bak, target)
            except OSError:
                pass
        _safe_remove(tmp)
        raise AppError("E_WRITE_FAILED", detail=str(exc))
    _safe_remove(bak)
    return target


def commit_files(pairs):
    staged = []
    try:
        for path, data in pairs:
            target = os.path.abspath(os.fspath(path))
            os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
            tmp = _tmp_name(target)
            _write_tmp(tmp, data)
            staged.append((tmp, target))
    except OSError as exc:
        for tmp, _ in staged:
            _safe_remove(tmp)
        raise AppError("E_WRITE_FAILED", detail=str(exc))
    committed = []
    for tmp, target in staged:
        try:
            if os.path.exists(target):
                os.replace(target, target + ".bak")
            os.replace(tmp, target)
            committed.append(target)
        except OSError as exc:
            _safe_remove(tmp)
            raise AppError("E_WRITE_FAILED", detail=str(exc))
    for _, target in staged:
        _safe_remove(target + ".bak")
    return committed