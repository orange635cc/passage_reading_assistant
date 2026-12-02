"""静态资源托管：路径沙箱、MIME 白名单与 ETag。"""

import mimetypes
import os
from urllib.parse import unquote

from infra.errors import AppError
from infra.store import paths

STATIC_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static"
)
MAX_FILE_BYTES = 5 * 1024 * 1024
ALLOWED_EXT = {".html", ".css", ".js", ".svg", ".png", ".ico"}
_MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def _resolve(rel):
    cleaned = unquote(rel or "").strip()
    if cleaned in ("", "/"):
        cleaned = "index.html"
    else:
        cleaned = cleaned.lstrip("/")
    try:
        return paths.resolve_in(STATIC_ROOT, cleaned)
    except AppError:
        raise AppError("E_PATH_FORBIDDEN", detail=cleaned)


def serve(path, headers=None):
    headers = headers or {}
    target = _resolve(path)
    if not os.path.isfile(target):
        raise AppError("E_NOT_FOUND", detail="静态资源不存在")
    ext = os.path.splitext(target)[1].lower()
    if ext not in ALLOWED_EXT:
        raise AppError("E_NOT_FOUND", detail="不支持的静态资源类型")
    size = os.path.getsize(target)
    if size > MAX_FILE_BYTES:
        raise AppError("E_REQUEST_TOO_LARGE", detail="静态资源超过 5 MB")
    stat = os.stat(target)
    etag = '"{}"'.format(("%x-%x" % (int(stat.st_mtime), size)))
    if headers.get("If-None-Match") == etag:
        return {"status": 304, "body": b"", "headers": {"ETag": etag}}
    try:
        with open(target, "rb") as handle:
            body = handle.read()
    except OSError:
        raise AppError("E_NOT_FOUND", detail="静态资源不可读")
    content_type = _MIME.get(ext) or mimetypes.guess_type(target)[0] or "application/octet-stream"
    return {
        "status": 200,
        "body": body,
        "headers": {"Content-Type": content_type, "ETag": etag},
    }