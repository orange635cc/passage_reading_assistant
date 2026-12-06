"""时间、版本与静态资源版本计算。"""

import hashlib
import os
import time
from datetime import datetime

VERSION = "1.0.0"


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def static_version(static_dir):
    digest = hashlib.sha256()
    if not os.path.isdir(static_dir):
        return "00000000"
    for root, dirs, files in os.walk(static_dir):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(root, name)
            rel = os.path.relpath(path, static_dir).replace("\\", "/")
            digest.update(rel.encode("utf-8"))
            try:
                with open(path, "rb") as f:
                    while True:
                        chunk = f.read(65536)
                        if not chunk:
                            break
                        digest.update(chunk)
            except OSError:
                continue
    return digest.hexdigest()[:8]


def elapsed_ms(start):
    return int((time.perf_counter() - start) * 1000)