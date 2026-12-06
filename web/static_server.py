"""静态资源托管：路径沙箱、MIME 白名单与 ETag。"""

import mimetypes
import os
from urllib.parse import unquote

from infra.errors import AppError
from infra.store import paths

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_ROOT = os.path.join(PROJECT_ROOT, "static")
VENDOR_ROOT = os.path.join(PROJECT_ROOT, "vendor")
VENDOR_PREFIX = "/vendor/"
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_VENDOR_FILE_BYTES = 8 * 1024 * 1024
ALLOWED_EXT = {".html", ".css", ".js", ".svg", ".png", ".ico"}
# vendor 仅追加的扩展名（主 static 白名单不受影响）
ALLOWED_EXT_VENDOR = {
    ".mjs",
    ".js",
    ".css",
    ".wasm",
    ".bcmap",
    ".pfb",
    ".ttf",
    ".woff",
    ".woff2",
    ".json",
    ".map",
}
_MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}
_MIME_VENDOR = {
    ".mjs": "text/javascript; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".wasm": "application/wasm",
    ".json": "application/json; charset=utf-8",
    ".map": "application/json; charset=utf-8",
    ".ttf": "font/ttf",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".bcmap": "application/octet-stream",
    ".pfb": "application/octet-stream",
}


def _resolve_in(root, rel):
    try:
        return paths.resolve_in(root, rel)
    except AppError:
        raise AppError("E_PATH_FORBIDDEN", detail=rel)


def _resolve(rel):
    cleaned = unquote(rel or "").strip()
    if cleaned in ("", "/"):
        cleaned = "index.html"
    else:
        cleaned = cleaned.lstrip("/")
    return _resolve_in(STATIC_ROOT, cleaned)


def _serve_file(target, allowed_ext, mime_map, max_bytes, headers):
    if not os.path.isfile(target):
        raise AppError("E_NOT_FOUND", detail="静态资源不存在")
    ext = os.path.splitext(target)[1].lower()
    if ext not in allowed_ext:
        raise AppError("E_NOT_FOUND", detail="不支持的静态资源类型")
    size = os.path.getsize(target)
    if size > max_bytes:
        raise AppError("E_REQUEST_TOO_LARGE", detail="静态资源超过上限")
    stat = os.stat(target)
    etag = '"{}"'.format(("%x-%x" % (stat.st_mtime_ns, size)))
    if headers.get("If-None-Match") == etag:
        return {"status": 304, "body": b"", "headers": {"ETag": etag}}
    try:
        with open(target, "rb") as handle:
            body = handle.read()
    except OSError:
        raise AppError("E_NOT_FOUND", detail="静态资源不可读")
    content_type = mime_map.get(ext) or mimetypes.guess_type(target)[0] or "application/octet-stream"
    return {
        "status": 200,
        "body": body,
        "headers": {"Content-Type": content_type, "ETag": etag},
    }


def serve(path, headers=None):
    headers = headers or {}
    cleaned = unquote(path or "").strip()
    if cleaned.startswith(VENDOR_PREFIX):
        rel = cleaned[len(VENDOR_PREFIX):]
        if rel == "":
            raise AppError("E_NOT_FOUND", detail="vendor 资源不存在")
        target = _resolve_in(VENDOR_ROOT, rel)
        return _serve_file(target, ALLOWED_EXT_VENDOR, _MIME_VENDOR, MAX_VENDOR_FILE_BYTES, headers)
    return _serve_file(_resolve(path), ALLOWED_EXT, _MIME, MAX_FILE_BYTES, headers)
