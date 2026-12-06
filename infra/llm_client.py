"""可选模型访问客户端：urllib 调用、超时、外发裁剪、降级映射。"""

import json
import socket
import ssl
import time
import urllib.error
import urllib.request

from core.translation.parse import ParseError, parse_batch
from core.translation.prompt import build_messages

from . import logger
from .errors import AppError

MAX_PROMPT_CHARS = 3000
CONNECT_TIMEOUT = 3

TRANSLATE_TIMEOUT_MS = 8000
TRANSLATE_CONNECT_TIMEOUT = 3
TRANSLATE_READ_TIMEOUT = 5
TRANSLATE_MAX_CHARS = 3000

_SYSTEM_PROMPT = "仅依据用户提供的论文片段作答，不得编造，不得生成或改写原文。"


def _gate(cfg):
    if cfg.get("offline", False):
        raise AppError("E_OFFLINE_BLOCKED")


def redact_payload(payload):
    sensitive = {"authorization", "api_key", "token", "credential"}

    def walk(value):
        if isinstance(value, dict):
            return {k: ("***" if k.lower() in sensitive else walk(v)) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(item) for item in value]
        return value

    return walk(payload)


def _build_payload(cfg, question, snippets):
    text = str(question or "")
    for snippet in snippets or []:
        text += "\n" + str(snippet)
    text = text[:MAX_PROMPT_CHARS]
    return {
        "model": cfg.get("model") or "default",
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
    }


def _parse_response(body):
    try:
        data = json.loads(body)
    except ValueError:
        return body
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return data.get("content") or body


def _post(cfg, payload):
    address = cfg.get("address")
    if not address:
        raise AppError("E_MODEL_UNAVAILABLE", detail="未配置模型地址")
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(address, data=data, method="POST")
    request.add_header("Content-Type", "application/json")
    credential = cfg.get("credential")
    if credential:
        request.add_header("Authorization", "Bearer " + credential)
    context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=CONNECT_TIMEOUT, context=context) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise AppError("E_MODEL_UNAUTHORIZED", detail=str(exc.code))
        raise AppError("E_MODEL_UNAVAILABLE", detail=str(exc.code))
    except (urllib.error.URLError, socket.timeout, OSError) as exc:
        raise AppError("E_MODEL_UNAVAILABLE", detail=str(exc))
    return _parse_response(body)


def complete(cfg, question, snippets):
    _gate(cfg)
    payload = _build_payload(cfg, question, snippets)
    prompt_chars = len(str(question or "")) + sum(len(str(s)) for s in (snippets or []))
    try:
        result = _post(cfg, payload)
        logger.get_logger().info("model_call status=ok outbound_chars=%s", min(prompt_chars, MAX_PROMPT_CHARS))
        return result
    except AppError as exc:
        logger.get_logger().warning("model_call status=%s", exc.code)
        raise


def test_connection(cfg):
    _gate(cfg)
    try:
        _post(cfg, _build_payload(cfg, "ping", []))
        return {"ok": True, "message": "连接成功"}
    except AppError as exc:
        return {"ok": False, "code": exc.code, "message": exc.message}

def _post_json(cfg, payload, connect_timeout=None, read_timeout=None):
    address = cfg.get("address")
    if not address:
        raise AppError("E_MODEL_UNAVAILABLE", detail="未配置模型地址")
    connect_value = float(
        connect_timeout if connect_timeout is not None else TRANSLATE_CONNECT_TIMEOUT
    )
    read_value = float(
        read_timeout if read_timeout is not None else TRANSLATE_READ_TIMEOUT
    )
    timeout = min(max(connect_value, read_value), connect_value + read_value)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(address, data=data, method="POST")
    request.add_header("Content-Type", "application/json")
    credential = cfg.get("credential")
    if credential:
        request.add_header("Authorization", "Bearer " + credential)
    context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            return response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise AppError("E_MODEL_UNAUTHORIZED", detail=str(exc.code))
        raise AppError("E_MODEL_UNAVAILABLE", detail=str(exc.code))
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (socket.timeout, TimeoutError)):
            raise TimeoutError(str(exc.reason))
        raise AppError("E_MODEL_UNAVAILABLE", detail=str(exc.reason))
    except (socket.timeout, TimeoutError):
        raise
    except OSError as exc:
        raise AppError("E_MODEL_UNAVAILABLE", detail=str(exc))


def translate(cfg, items, src_lang, dst_lang):
    started = time.monotonic()
    deadline = started + (TRANSLATE_TIMEOUT_MS / 1000.0)
    payload_items = [
        {
            "id": int(item["id"]),
            "text": str(item.get("text") or ""),
            "char_count": int(item.get("char_count") or 0),
            "order": int(item.get("order") or 0),
        }
        for item in items or []
    ]
    src_chars = sum(len(item["text"]) for item in payload_items)
    result = {
        "status": "failed",
        "results": {},
        "error_sub": None,
        "elapsed_ms": 0,
        "src_chars": src_chars,
    }
    if cfg.get("offline", False):
        result["status"] = "skipped"
        result["error_sub"] = "translate_offline"
    elif src_chars > TRANSLATE_MAX_CHARS:
        result["error_sub"] = "translate_too_large"
    elif not payload_items:
        result["status"] = "skipped"
        result["error_sub"] = "translate_empty"
    else:
        payload = {
            "model": cfg.get("model") or "default",
            "temperature": 0,
            "messages": build_messages(payload_items, src_lang, dst_lang),
        }
        try:
            remaining = max(0.1, deadline - time.monotonic())
            raw = _post_json(
                cfg,
                payload,
                connect_timeout=min(TRANSLATE_CONNECT_TIMEOUT, remaining),
                read_timeout=min(TRANSLATE_READ_TIMEOUT, remaining),
            )
            content = _parse_response(raw)
            result["results"] = parse_batch(
                content, [item["id"] for item in payload_items]
            )
            result["status"] = "ok"
        except (socket.timeout, TimeoutError):
            result["status"] = "timeout"
            result["error_sub"] = "translate_timeout"
        except ParseError as exc:
            result["status"] = "failed"
            result["error_sub"] = "translate_" + str(exc.reason)
        except AppError as exc:
            result["status"] = "failed"
            if exc.code == "E_MODEL_UNAUTHORIZED":
                result["error_sub"] = "translate_unauthorized"
            elif exc.code == "E_OFFLINE_BLOCKED":
                result["status"] = "skipped"
                result["error_sub"] = "translate_offline"
            else:
                result["error_sub"] = "translate_upstream"
        except Exception:  # noqa: BLE001
            result["status"] = "failed"
            result["error_sub"] = "translate_upstream"
    result["elapsed_ms"] = int((time.monotonic() - started) * 1000)
    logger.get_logger().info(
        "model_call purpose=translation status=%s outbound_chars=%s elapsed_ms=%s",
        result["status"],
        min(src_chars, TRANSLATE_MAX_CHARS),
        result["elapsed_ms"],
    )
    return result

VISION_CONNECT_TIMEOUT = 3
VISION_READ_TIMEOUT = 30
VISION_MAX_TOKENS = 1200


def _vision_payload(cfg, prompt, images):
    content = [{"type": "text", "text": str(prompt or "")}]
    for image in images or []:
        mime = str((image or {}).get("mime") or "image/jpeg")
        data = str((image or {}).get("data") or "")
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": "data:{};base64,{}".format(mime, data)},
            }
        )
    return {
        "model": cfg.get("model") or "default",
        "temperature": 0,
        "max_tokens": VISION_MAX_TOKENS,
        "messages": [{"role": "user", "content": content}],
    }


def complete_vision(cfg, prompt, images, timeout=VISION_READ_TIMEOUT):
    """页面图像视觉请求（仅新增；不改 complete/translate 语义）。

    日志只记页数/字符数/状态/耗时，绝不记录 Authorization 或图像 base64。
    """
    started = time.monotonic()
    _gate(cfg)
    payload = _vision_payload(cfg, prompt, images)
    image_count = len(images or [])
    base64_chars = sum(len(str((image or {}).get("data") or "")) for image in images or [])
    try:
        raw = _post_json(
            cfg,
            payload,
            connect_timeout=min(VISION_CONNECT_TIMEOUT, timeout),
            read_timeout=timeout,
        )
        result = _parse_response(raw)
        logger.get_logger().info(
            "model_call purpose=vision status=ok images=%s base64_chars=%s elapsed_ms=%s",
            image_count,
            base64_chars,
            int((time.monotonic() - started) * 1000),
        )
        return result
    except AppError as exc:
        logger.get_logger().warning(
            "model_call purpose=vision status=%s images=%s base64_chars=%s",
            exc.code,
            image_count,
            base64_chars,
        )
        raise
    except (socket.timeout, TimeoutError):
        logger.get_logger().warning(
            "model_call purpose=vision status=timeout images=%s base64_chars=%s",
            image_count,
            base64_chars,
        )
        raise