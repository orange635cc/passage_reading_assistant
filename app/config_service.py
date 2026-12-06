"""运行配置与可选模型访问配置服务。"""

import os

from infra import clock, llm_client
from infra.errors import ERROR_CODES, AppError
from infra.store import paths

from . import repo


def _service_path():
    return os.path.join(paths.data_dir(), "config", "service.json")


def _model_path():
    return os.path.join(paths.data_dir(), "config", "model.json")


def _default_service():
    return {
        "format_version": 1,
        "offline": True,
        "mode": "retrieval",
        "log_level": "INFO",
        "translation_enabled": True,
    }


def _translation_enabled(service):
    value = service.get("translation_enabled", True)
    return value if isinstance(value, bool) else True


def translation_gate(service=None, model=None):
    service = service if service is not None else _load_service()
    enabled = _translation_enabled(service)
    if not enabled:
        return {"enabled": False, "available": False, "degraded_reason": "disabled_by_user"}
    if bool(service.get("offline", True)):
        return {"enabled": True, "available": False, "degraded_reason": "offline"}
    if model is None:
        model = repo.read_json_abs(_model_path(), default={}) or {}
    last_test = model.get("last_test") or {}
    if not model.get("address") or last_test.get("ok") is not True:
        return {"enabled": True, "available": False, "degraded_reason": "model_unavailable"}
    return {"enabled": True, "available": True, "degraded_reason": None}


def _load_service():
    data = repo.read_json_abs(_service_path())
    if not data:
        data = _default_service()
        os.makedirs(os.path.dirname(_service_path()), exist_ok=True)
        repo.write_json_abs(_service_path(), data)
    return data


def _mask_value(value):
    if not value:
        return ""
    if len(value) <= 4:
        return "****"
    return value[:3] + "****" + value[-4:]


def _is_enabled(model, service):
    last_test = model.get("last_test") or {}
    return (
        bool(model.get("address"))
        and not service.get("offline", True)
        and last_test.get("ok") is True
    )


def _mask_model(model, service=None):
    if service is None:
        service = _load_service()
    credential = model.get("credential")
    return {
        "configured": bool(model.get("address")),
        "enabled": _is_enabled(model, service),
        "address_masked": _mask_value(model.get("address", "")),
        "credential_masked": _mask_value(credential),
        "has_credential": bool(credential),
        "model": model.get("model", ""),
        "last_test": model.get("last_test"),
    }


def get_settings():
    service = _load_service()
    model = repo.read_json_abs(_model_path(), default={}) or {}
    return {
        "offline": service.get("offline", True),
        "mode": service.get("mode", "retrieval"),
        "translation_enabled": _translation_enabled(service),
        "version": clock.VERSION,
        "static_version": service.get("static_version", ""),
        "model": _mask_model(model, service),
        "limits": {"max_batch_papers": 5, "storage_limit_bytes": 2 * 1024 * 1024 * 1024},
    }


def update_settings(offline=None, confirm=False, translation_enabled=None):
    if offline is None and translation_enabled is None:
        raise AppError("E_FIELD_INVALID", detail="缺少设置字段")
    service = _load_service()
    changed = False
    if offline is not None:
        if offline is False and service.get("offline", True) is True and not confirm:
            raise AppError("E_CONFIRM_REQUIRED", detail="关闭离线开关需要 confirm:true")
        service["offline"] = bool(offline)
        if service["offline"]:
            service["mode"] = "retrieval"
        changed = True
    if translation_enabled is not None:
        if not isinstance(translation_enabled, bool):
            raise AppError("E_FIELD_INVALID", detail={"sub": "enabled_not_bool"})
        if _translation_enabled(service) is not translation_enabled:
            changed = True
        service["translation_enabled"] = translation_enabled
    repo.write_json_abs(_service_path(), service)
    notice = ""
    if not service.get("offline", True):
        notice = "已允许向配置的模型服务发送问题和所选论文的解析正文，用于阅读与总结；不发送本机路径或原始 PDF 文件。"
    return {
        "offline": service.get("offline", True),
        "mode": service.get("mode", "retrieval"),
        "translation_enabled": _translation_enabled(service),
        "changed": changed,
        "notice": notice,
    }


def get_model_config():
    model = repo.read_json_abs(_model_path(), default={}) or {}
    return _mask_model(model, _load_service())


def save_model_config(address, credential=None, model_name=None):
    if not address or not isinstance(address, str):
        raise AppError("E_FIELD_INVALID", detail="模型地址不能为空")
    llm_client.validate_address(address)
    if credential is not None and not isinstance(credential, str):
        raise AppError("E_FIELD_INVALID", detail="凭证必须为字符串")
    if model_name is not None and not isinstance(model_name, str):
        raise AppError("E_FIELD_INVALID", detail="模型名称必须为字符串")
    data = repo.read_json_abs(_model_path(), default={}) or {}
    data["address"] = address
    data["format_version"] = 1
    if credential:
        data["credential"] = credential
    if model_name:
        data["model"] = model_name
    data.pop("last_test", None)
    service = _load_service()
    os.makedirs(os.path.dirname(_model_path()), exist_ok=True)
    repo.write_json_abs(_model_path(), data)
    try:
        os.chmod(_model_path(), 0o600)
    except OSError:
        pass
    return _mask_model(data, service)


def delete_model_config():
    if os.path.exists(_model_path()):
        os.remove(_model_path())
    service = _load_service()
    service["mode"] = "retrieval"
    repo.write_json_abs(_service_path(), service)
    return get_settings()


def test_model():
    service = _load_service()
    if service.get("offline", True):
        raise AppError("E_OFFLINE_BLOCKED", detail="离线开关已开启")
    model = repo.read_json_abs(_model_path(), default={}) or {}
    if not model.get("address"):
        return {"ok": False, "code": "E_MODEL_UNAVAILABLE", "message": "请先保存模型地址"}
    cfg = {
        "offline": False,
        "address": model.get("address"),
        "credential": model.get("credential"),
        "model": model.get("model"),
    }
    result = llm_client.test_connection(cfg)
    model["last_test"] = {"ok": bool(result.get("ok")), "at": clock.now_iso(), "message": result.get("message")}
    repo.write_json_abs(_model_path(), model)
    return result


def model_config_internal():
    model = repo.read_json_abs(_model_path(), default={}) or {}
    service = _load_service()
    return {
        "offline": service.get("offline", True),
        "address": model.get("address"),
        "credential": model.get("credential"),
        "model": model.get("model"),
        "enabled": _is_enabled(model, service),
    }


def build_diagnostics():
    scale = {"batches": 0, "papers": 0, "cards": 0, "tables": 0}
    for batch in repo.list_batches():
        scale["batches"] += 1
        scale["papers"] += len(batch.get("papers", []))
    return {
        "version": clock.VERSION,
        "time": clock.now_iso(),
        "error_codes": list(ERROR_CODES.keys()),
        "data_scale": scale,
    }
