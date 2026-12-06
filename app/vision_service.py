"""r16 视觉/OCR 页面解析服务（5.2）。

约束：显式触发 + 已配置且非离线 + 已测通才外发；图像仅内存，不落盘、
不写 QARecord/trace；日志不含图像 base64/凭据/正文。失败一律降级并回因。
"""

import base64
import os
import socket
import time

from infra import llm_client, logger
from infra.errors import AppError
from infra.store import paths

from . import config_service, repo

VISION_PARSE_ENABLED = True

MAX_VISION_PAGES = 2
MAX_PAGE_BYTES = int(1.5 * 1024 * 1024)
MAX_VISION_BODY_BYTES = 3 * 1024 * 1024
VISION_TIMEOUT_SECONDS = 30

_MIME_ALLOWLIST = ("image/jpeg", "image/png")
_UNSUPPORTED_HTTP_DETAILS = ("400", "404", "405", "415", "422", "501")
_PROMPT = (
    "请逐字提取本页图像中的正文与公式（公式保留为 LaTeX），"
    "保持原有段落顺序；只输出页面内容，不要解释或补充。"
)


def _last_test():
    path = os.path.join(paths.data_dir(), "config", "model.json")
    model = repo.read_json_abs(path, default={}) or {}
    last = model.get("last_test")
    return last if isinstance(last, dict) else {}


def _model_config():
    cfg = dict(config_service.model_config_internal())
    cfg["last_test"] = _last_test()
    return cfg


def gate(cfg, explicit):
    """四条件门控：显式触发、非离线、已配置地址、已测通且启用。"""
    cfg = cfg or {}
    if not explicit:
        return {"ok": False, "reason": "not_explicit"}
    if cfg.get("offline", True):
        return {"ok": False, "reason": "offline"}
    if not cfg.get("address"):
        return {"ok": False, "reason": "not_configured"}
    last_test = cfg.get("last_test") or {}
    if not last_test.get("ok"):
        return {"ok": False, "reason": "untested"}
    if not cfg.get("enabled"):
        return {"ok": False, "reason": "disabled"}
    return {"ok": True, "reason": "ok"}


def _decoded_bytes(data):
    clean = str(data or "").rstrip("=")
    return (len(clean) * 3) // 4


def validate_images(images):
    if not isinstance(images, list) or not images:
        raise AppError("E_FIELD_INVALID", detail={"sub": "images"})
    for image in images:
        if not isinstance(image, dict):
            raise AppError("E_FIELD_INVALID", detail={"sub": "images"})
        page = image.get("page")
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            raise AppError("E_FIELD_INVALID", detail={"sub": "images"})
        if image.get("mime") not in _MIME_ALLOWLIST:
            raise AppError("E_FIELD_INVALID", detail={"sub": "images"})
        data = image.get("data")
        if not isinstance(data, str) or not data or data.startswith("data:"):
            raise AppError("E_FIELD_INVALID", detail={"sub": "images"})
        try:
            base64.b64decode(data, validate=True)
        except (ValueError, TypeError):
            raise AppError("E_FIELD_INVALID", detail={"sub": "images"})


def check_limits(images):
    """后端复核：≤2 页、单页 ≤1.5 MB、请求体 ≤3 MB（base64 实际长度）。"""
    list_images = images if isinstance(images, list) else []
    page_bytes = 0
    body_bytes = 0
    if len(list_images) > MAX_VISION_PAGES:
        raise AppError("E_REQUEST_TOO_LARGE", detail={"sub": "too_many_pages"})
    for image in list_images:
        data = str((image or {}).get("data") or "")
        mime = str((image or {}).get("mime") or "")
        size = _decoded_bytes(data)
        body_bytes += len(data) + 128 + len(mime)
        page_bytes = max(page_bytes, size)
        if size > MAX_PAGE_BYTES:
            raise AppError("E_REQUEST_TOO_LARGE", detail={"sub": "page_too_large"})
    if body_bytes > MAX_VISION_BODY_BYTES:
        raise AppError("E_REQUEST_TOO_LARGE", detail={"sub": "body_too_large"})
    return {"ok": True, "page_bytes": page_bytes, "body_bytes": body_bytes}


def _degraded(reason, page, started):
    return {
        "status": "degraded",
        "degraded_reason": reason,
        "page": page,
        "elapsed_ms": int((time.monotonic() - started) * 1000),
    }


def parse_page(batch, request):
    """单页视觉解析：显式、在线、已测通才调用模型；否则本地降级。"""
    started = time.monotonic()
    request = request or {}
    images = request.get("images") or []
    vision = request.get("vision") or {}
    page = vision.get("page") if isinstance(vision, dict) else None
    if not VISION_PARSE_ENABLED:
        return _degraded("vision_disabled", page, started)
    cfg = _model_config()
    verdict = gate(cfg, explicit=True)
    if not verdict["ok"]:
        return _degraded("vision_" + verdict["reason"], page, started)
    validate_images(images)
    check_limits(images)
    try:
        text = llm_client.complete_vision(
            cfg, _PROMPT, images, timeout=VISION_TIMEOUT_SECONDS
        )
    except (socket.timeout, TimeoutError):
        logger.get_logger().info(
            "vision_page page=%s status=timeout elapsed_ms=%s",
            page,
            int((time.monotonic() - started) * 1000),
        )
        result = _degraded("vision_timeout", page, started)
        result["status"] = "timeout"
        return result
    except AppError as exc:
        detail = str(exc.detail or "")
        if exc.code == "E_MODEL_UNAUTHORIZED":
            reason = "vision_unauthorized"
        elif detail in _UNSUPPORTED_HTTP_DETAILS:
            reason = "vision_unsupported"
        else:
            reason = "vision_upstream"
        logger.get_logger().info(
            "vision_page page=%s status=degraded reason=%s elapsed_ms=%s",
            page,
            reason,
            int((time.monotonic() - started) * 1000),
        )
        return _degraded(reason, page, started)
    except Exception:  # noqa: BLE001
        logger.get_logger().info(
            "vision_page page=%s status=failed elapsed_ms=%s",
            page,
            int((time.monotonic() - started) * 1000),
        )
        return {
            "status": "failed",
            "degraded_reason": "vision_upstream",
            "page": page,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
        }
    elapsed = int((time.monotonic() - started) * 1000)
    logger.get_logger().info(
        "vision_page page=%s status=ok chars=%s elapsed_ms=%s",
        page,
        len(str(text or "")),
        elapsed,
    )
    return {
        "status": "ok",
        "text": str(text or ""),
        "page": page,
        "source": "model_vision",
        "elapsed_ms": elapsed,
    }