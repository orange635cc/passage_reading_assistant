"""工作区存储初始化。"""

import os
import uuid

from .. import clock
from ..errors import AppError
from . import paths

LIMIT_BYTES = 2 * 1024 * 1024 * 1024
MAX_PATH_LEN = 260


def init_workspace(data_dir):
    abs_dir = os.path.abspath(os.path.expanduser(os.fspath(data_dir)))
    if len(abs_dir) > MAX_PATH_LEN:
        raise AppError("E_DIR_NOT_WRITABLE", detail="数据目录路径超过 260 字符")
    try:
        os.makedirs(abs_dir, exist_ok=True)
    except OSError as exc:
        raise AppError("E_DIR_NOT_WRITABLE", detail=str(exc))
    probe = os.path.join(abs_dir, ".write_probe")
    try:
        with open(probe, "wb") as handle:
            handle.write(b"ok")
        os.remove(probe)
    except OSError as exc:
        raise AppError("E_DIR_NOT_WRITABLE", detail=str(exc))
    paths.set_data_dir(abs_dir)
    for sub in ("config", "batches", "records", "logs", "quarantine", "imports"):
        os.makedirs(os.path.join(abs_dir, sub), exist_ok=True)
    workspace_path = os.path.join(abs_dir, "workspace.json")
    if not os.path.exists(workspace_path):
        from .jsonio import write_json

        write_json(
            "workspace.json",
            {
                "workspace_id": "w_" + uuid.uuid4().hex[:12],
                "format_version": 1,
                "created_at": clock.now_iso(),
                "limit_bytes": LIMIT_BYTES,
            },
            base=abs_dir,
        )
    return abs_dir