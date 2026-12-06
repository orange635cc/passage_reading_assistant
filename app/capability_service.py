"""跨语言能力声明：本地派生、无网络、不落盘。"""

from core.translation import LIMITS as TRANSLATION_LIMITS
from core.translation import TARGET_LANG

from . import config_service, repo

LEVEL_OFFLINE = "offline_limited"
LEVEL_ONLINE = "online_enhanced"

LIMITS = {
    "expand_terms_max": 32,
    "outbound_chars": 3000,
    "enhance_timeout_ms": 8000,
    "quote_chars": 200,
    "quotes_total_chars": 800,
}

LEXICON_LIMITS = {
    "builtin_max": 2000,
    "user_max": 2000,
    "side_chars": 40,
    "en_max": 8,
}

_EMPTY_LEXICON = {"total": 0, "builtin": 0, "user": 0, "version": 0}


def _lexicon_stats():
    try:
        from . import lexicon_service
    except ImportError:
        return dict(_EMPTY_LEXICON)
    try:
        stats = lexicon_service.stats()
    except Exception:  # noqa: BLE001
        return dict(_EMPTY_LEXICON)
    if not isinstance(stats, dict):
        return dict(_EMPTY_LEXICON)
    return {
        "total": int(stats.get("total") or 0),
        "builtin": int(stats.get("builtin") or 0),
        "user": int(stats.get("user") or 0),
        "version": int(stats.get("version") or 0),
    }


def _alignment_stats():
    with_terms = 0
    absent = 0
    for batch in repo.list_batches():
        for paper in batch.get("papers", []):
            path = repo.paper_dir(batch["batch_id"], paper["paper_id"]) + "/bilingual.json"
            data = repo.read_json_abs(path)
            if isinstance(data, dict) and data.get("status") in ("present", "partial"):
                with_terms += 1
            else:
                absent += 1
    return {"papers_with_terms": with_terms, "papers_absent": absent}


def _derive(settings):
    offline = bool(settings.get("offline", True))
    model = settings.get("model") or {}
    configured = bool(model.get("configured"))
    enabled = bool(model.get("enabled"))
    if offline:
        air_gap_reason = "OFFLINE_ON"
    elif not configured:
        air_gap_reason = "MODEL_NOT_CONFIGURED"
    elif not enabled:
        air_gap_reason = "MODEL_TEST_FAILED"
    else:
        air_gap_reason = None
    level = LEVEL_ONLINE if (enabled and not offline) else LEVEL_OFFLINE
    return level, air_gap_reason, enabled


def _notice(level, air_gap_reason):
    if level == LEVEL_ONLINE:
        return "跨语言能力：在线增强（仅在启用后发送问题与必要术语，不提供全文翻译）。"
    reason = {
        "OFFLINE_ON": "离线开关已开启",
        "MODEL_NOT_CONFIGURED": "未配置模型服务",
        "MODEL_TEST_FAILED": "模型连接未通过测试",
        "CONFIG_UNAVAILABLE": "配置读取失败",
    }.get(air_gap_reason, "")
    suffix = "，{}".format(reason) if reason else ""
    return "跨语言能力：离线有限（仅依据内置中英术语表与论文内中英对照{}；不提供全文翻译）。".format(
        suffix
    )


def _translation_block():
    try:
        gate = config_service.translation_gate()
    except Exception:  # noqa: BLE001
        gate = {"enabled": True, "available": False, "degraded_reason": "offline"}
    enabled = bool(gate.get("enabled"))
    return {
        "available": bool(gate.get("available")),
        "enabled": enabled,
        "degraded_reason": gate.get("degraded_reason") if enabled else None,
        "target_lang": TARGET_LANG,
        "limits": dict(TRANSLATION_LIMITS),
    }


def capabilities():
    try:
        settings = config_service.get_settings()
        level, air_gap_reason, enabled = _derive(settings)
    except Exception:  # noqa: BLE001
        level, air_gap_reason, enabled = LEVEL_OFFLINE, "CONFIG_UNAVAILABLE", False
    try:
        lexicon = _lexicon_stats()
    except Exception:  # noqa: BLE001
        lexicon = dict(_EMPTY_LEXICON)
    try:
        alignment = _alignment_stats()
    except Exception:  # noqa: BLE001
        alignment = {"papers_with_terms": 0, "papers_absent": 0}
    try:
        translation = _translation_block()
    except Exception:  # noqa: BLE001
        translation = {
            "available": False,
            "enabled": True,
            "degraded_reason": "offline",
            "target_lang": TARGET_LANG,
            "limits": dict(TRANSLATION_LIMITS),
        }
    return {
        "cross_lingual": {
            "level": level,
            "enhance_default": False,
            "enhance_enabled": False,
            "enhance_available": bool(enabled),
            "air_gap_reason": air_gap_reason,
        },
        "lexicon": dict(lexicon, limits=dict(LEXICON_LIMITS)),
        "paper_alignment": alignment,
        "translation": translation,
        "limits": dict(LIMITS),
        "notice": _notice(level, air_gap_reason),
    }