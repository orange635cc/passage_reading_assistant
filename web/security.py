"""同源校验、请求体限额、二次确认与上传解析。"""

from email.parser import BytesParser
from email.policy import default as email_policy
from urllib.parse import urlsplit

from infra.errors import AppError

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MAX_JSON_BYTES = 1024 * 1024
MAX_UPLOAD_BYTES = 52 * 1024 * 1024


def _split_host(value):
    if not value:
        return None, None
    try:
        parsed = urlsplit("//" + value)
        port = parsed.port
    except ValueError:
        return None, None
    return parsed.hostname, port


def check_host(headers, port):
    name, host_port = _split_host(headers.get("Host"))
    if name is None:
        return False
    if name.lower() not in LOOPBACK_HOSTS:
        return False
    return host_port is None or int(host_port) == int(port)


def _allowed_origins(port):
    return {
        "http://127.0.0.1:{}".format(port),
        "http://localhost:{}".format(port),
    }


def check_origin(headers, port):
    origin = headers.get("Origin")
    if origin:
        return origin in _allowed_origins(port)
    site = headers.get("Sec-Fetch-Site")
    if site in ("same-origin", "none"):
        return True
    return headers.get("X-Requested-With") == "XMLHttpRequest"


def read_idempotency_key(headers):
    value = headers.get("Idempotency-Key")
    if not value:
        return None
    text = str(value).strip()
    if not text or len(text) > 128:
        raise AppError("E_FIELD_INVALID", detail="Idempotency-Key 长度需为 1-128")
    return text


def read_body(handler, max_bytes):
    raw_length = handler.headers.get("Content-Length")
    if raw_length is None:
        return b""
    try:
        length = int(raw_length)
    except (TypeError, ValueError):
        raise AppError("E_FIELD_INVALID", detail="Content-Length 非法")
    if length < 0:
        raise AppError("E_FIELD_INVALID", detail="Content-Length 非法")
    if length > max_bytes:
        handler.close_connection = True
        raise AppError(
            "E_REQUEST_TOO_LARGE",
            detail={"limit": max_bytes, "received": length},
        )
    if length == 0:
        return b""
    return handler.rfile.read(length)


def require_confirm(payload, action="该操作"):
    if not isinstance(payload, dict) or payload.get("confirm") is not True:
        raise AppError("E_CONFIRM_REQUIRED", detail=action + "需要 confirm:true")


def parse_multipart(content_type, body):
    if not content_type or "multipart/form-data" not in content_type.lower():
        raise AppError("E_FILE_TYPE", detail="上传需使用 multipart/form-data")
    message = BytesParser(policy=email_policy).parsebytes(
        b"Content-Type: " + content_type.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
    )
    fields = {}
    if not message.is_multipart():
        raise AppError("E_FILE_TYPE", detail="上传内容不是合法的 multipart 请求")
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename()
        fields[name] = {"filename": filename, "data": payload}
    return fields