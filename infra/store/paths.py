"""路径规范化与沙箱：唯一路径来源。"""

import os
import re

from ..errors import AppError

_DATA_DIR = None
_TRACES_DIR = None
_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_BATCH_RE = re.compile(r"^b_[0-9]{14}_[A-Za-z0-9]{4}$")
_PAPER_RE = re.compile(r"^P[1-5]$")
_TRACE_ID_RE = re.compile(r"^tr_[0-9a-f]{12}$")


def set_data_dir(data_dir):
    global _DATA_DIR
    _DATA_DIR = os.path.abspath(os.fspath(data_dir))


def data_dir():
    if _DATA_DIR is None:
        raise AppError("E_DIR_NOT_WRITABLE", detail="数据目录未初始化")
    return _DATA_DIR


def set_traces_dir(traces_dir):
    global _TRACES_DIR
    _TRACES_DIR = os.path.abspath(os.fspath(traces_dir))


def traces_dir():
    if _TRACES_DIR is None:
        return os.path.join(data_dir(), "traces")
    return _TRACES_DIR


def trace_file(trace_id_value):
    if not isinstance(trace_id_value, str) or not _TRACE_ID_RE.match(trace_id_value):
        raise AppError("E_PATH_FORBIDDEN", detail=str(trace_id_value))
    return os.path.join(traces_dir(), trace_id_value + ".json")


def check_trace_id(trace_id_value):
    if not isinstance(trace_id_value, str) or not _TRACE_ID_RE.match(trace_id_value):
        raise AppError("E_PATH_FORBIDDEN", detail=str(trace_id_value))
    return trace_id_value


def resolve_in(base, rel):
    if not isinstance(rel, str) or rel == "":
        raise AppError("E_PATH_FORBIDDEN", detail=str(rel))
    if os.path.isabs(rel) or _DRIVE_RE.match(rel) or ".." in rel.replace("\\", "/").split("/"):
        raise AppError("E_PATH_FORBIDDEN", detail=rel)
    base_abs = os.path.realpath(os.fspath(base))
    target = os.path.realpath(os.path.join(base_abs, rel))
    if target != base_abs and not target.startswith(base_abs + os.sep):
        raise AppError("E_PATH_FORBIDDEN", detail=rel)
    return target


def check_batch_id(bid):
    if not isinstance(bid, str) or not _BATCH_RE.match(bid):
        raise AppError("E_PATH_FORBIDDEN", detail=str(bid))
    return bid


def check_paper_id(pid):
    if not isinstance(pid, str) or not _PAPER_RE.match(pid):
        raise AppError("E_PATH_FORBIDDEN", detail=str(pid))
    return pid


def batch_rel(bid):
    return "batches/" + check_batch_id(bid)


def batch_dir(bid):
    return os.path.join(data_dir(), "batches", check_batch_id(bid))


def paper_rel(bid, pid):
    return batch_rel(bid) + "/papers/" + check_paper_id(pid)


def paper_dir(bid, pid):
    return os.path.join(batch_dir(bid), "papers", check_paper_id(pid))


def card_rel(bid, card_id):
    return batch_rel(bid) + "/cards/" + _safe_name(card_id)


def card_path(bid, card_id):
    return os.path.join(batch_dir(bid), "cards", _safe_name(card_id))


def table_rel(bid, table_id):
    return batch_rel(bid) + "/tables/" + _safe_name(table_id)


def table_path(bid, table_id):
    return os.path.join(batch_dir(bid), "tables", _safe_name(table_id))


def record_rel(bid, month):
    return batch_rel(bid) + "/records/" + _safe_name(month) + ".jsonl"


def record_path(bid, month):
    return os.path.join(batch_dir(bid), "records", _safe_name(month) + ".jsonl")


def translations_dir(bid):
    return os.path.join(batch_dir(bid), "translations")


def _safe_name(name):
    if not isinstance(name, str) or not name or "/" in name or "\\" in name or ".." in name:
        raise AppError("E_PATH_FORBIDDEN", detail=str(name))
    return name