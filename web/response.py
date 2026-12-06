"""统一响应包、安全响应头与字节输出。"""

import json

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; "
        "style-src 'self' 'unsafe-inline'; script-src 'self'; "
        "worker-src 'self'; connect-src 'self'; base-uri 'none'; "
        "form-action 'self'; frame-ancestors 'none'"
    ),
}

ALLOWED_STATUS = {200, 202, 204, 400, 403, 404, 405, 409, 413, 415, 422, 428, 500, 503}

API_CACHE = "no-store"
# Files have stable URLs across local updates; revalidate imports on each reload.
STATIC_CACHE = "no-cache"


def _normalize_status(status):
    value = int(status or 200)
    if value in (504, 507):
        return 503
    if value not in ALLOWED_STATUS:
        return 500
    return value


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _write(handler, status, body, content_type, cache=API_CACHE, extra=None, include_body=True):
    status = _normalize_status(status)
    payload = body if isinstance(body, bytes) else dumps(body)
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Cache-Control", cache)
    for key, value in SECURITY_HEADERS.items():
        handler.send_header(key, value)
    for key, value in (extra or {}).items():
        handler.send_header(key, value)
    handler.send_header("Content-Length", str(0 if status == 204 else len(payload)))
    handler.end_headers()
    if include_body and getattr(handler, "command", "GET") != "HEAD" and status != 204 and payload:
        handler.wfile.write(payload)


def send_ok(handler, data, status=200, request_id="", elapsed_ms=0, extra=None):
    envelope = {
        "ok": True,
        "data": data,
        "meta": {"request_id": request_id, "elapsed_ms": elapsed_ms},
    }
    _write(handler, status, envelope, "application/json; charset=utf-8", extra=extra)


def send_error(handler, error, request_id="", elapsed_ms=0, extra=None):
    payload = {
        "ok": False,
        "error": error.to_payload(),
        "meta": {"request_id": request_id, "elapsed_ms": elapsed_ms},
    }
    _write(
        handler,
        getattr(error, "http_status", 500),
        payload,
        "application/json; charset=utf-8",
        extra=extra,
    )


def send_bytes(
    handler,
    payload,
    content_type,
    status=200,
    cache=API_CACHE,
    filename=None,
    extra=None,
):
    headers = dict(extra or {})
    if filename:
        headers["Content-Disposition"] = 'attachment; filename="{}"'.format(filename)
    _write(handler, status, payload, content_type, cache=cache, extra=headers)


def send_no_content(handler, extra=None):
    _write(handler, 204, b"", "text/plain; charset=utf-8", extra=extra)


def send_not_modified(handler, etag, cache=STATIC_CACHE):
    handler.send_response(304)
    handler.send_header("ETag", etag)
    handler.send_header("Cache-Control", cache)
    for key, value in SECURITY_HEADERS.items():
        handler.send_header(key, value)
    handler.send_header("Content-Length", "0")
    handler.end_headers()
