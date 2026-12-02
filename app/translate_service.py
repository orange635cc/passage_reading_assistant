"""译文编排服务：缓存命中、按需补译、结果回填与留痕的唯一 IO 边界。"""

import threading
import time

from core.translation import (
    LIMITS,
    STATUS_ABSENT,
    STATUS_FAILED,
    STATUS_OK,
    STATUS_PENDING,
    STATUS_QUOTA_EXCEEDED,
    STATUS_SKIPPED,
    STATUS_STALE,
    STATUS_TIMEOUT,
    TARGET_LANG,
)
from core.translation.parse import validate_item
from core.translation.prompt import build_segments
from core.translation.quota import (
    DisplayQuota,
    TranslationBudget,
    build_slot_id,
    parse_slot_id,
    plan_order,
)
from core.translation.text import (
    bucket_of,
    chars,
    detect_source_lang,
    normalize_source,
    should_translate,
    text_hash,
)
from infra import clock, llm_client, logger
from infra.errors import AppError

from . import config_service, repo

_INFLIGHT = {}
_INFLIGHT_LOCK = threading.Lock()
_REGISTRY = {}
_REGISTRY_LOCK = threading.Lock()


def _model_cfg():
    config = config_service.model_config_internal()
    return {
        "offline": bool(config.get("offline", True)),
        "address": config.get("address"),
        "credential": config.get("credential"),
        "model": config.get("model"),
    }


def _engine_id():
    return "openai-compat/" + str(_model_cfg().get("model") or "default")


def availability():
    gate = config_service.translation_gate()
    return {
        "available": bool(gate.get("available")),
        "enabled": bool(gate.get("enabled")),
        "degraded_reason": gate.get("degraded_reason"),
        "target_lang": TARGET_LANG,
        "limits": dict(LIMITS),
    }


def settings_view():
    view = availability()
    view["default_when_missing"] = True
    return view


def set_enabled(enabled, confirm=False):
    before = config_service.translation_gate().get("enabled")
    data = config_service.update_settings(translation_enabled=enabled, confirm=confirm)
    logger.get_logger().info(
        "translation_setting enabled=%s previous=%s changed=%s source=user",
        data.get("translation_enabled"),
        before,
        data.get("changed"),
    )
    again = config_service.translation_gate()
    return {
        "enabled": bool(data.get("translation_enabled")),
        "available": bool(again.get("available")),
        "changed": bool(data.get("changed")),
    }


def make_slot(kind, owner, field, source_text, order, index=None):
    return {
        "slot_id": build_slot_id(kind, owner, field, index),
        "kind": kind,
        "owner": str(owner),
        "field": field,
        "source_text": str(source_text or ""),
        "src_lang": detect_source_lang(source_text),
        "dst_lang": TARGET_LANG,
        "char_count": chars(source_text),
        "order": int(order),
    }


def register_slots(batch_id, slots):
    if not batch_id:
        return
    with _REGISTRY_LOCK:
        bucket = _REGISTRY.setdefault(str(batch_id), {})
        for slot in slots or []:
            bucket[slot["slot_id"]] = {
                "text_hash": text_hash(slot.get("source_text", "")),
                "kind": slot.get("kind"),
            }


def _in_flight(value):
    with _INFLIGHT_LOCK:
        return value in _INFLIGHT


def _mark_in_flight(values, active):
    with _INFLIGHT_LOCK:
        for value in values:
            if active:
                _INFLIGHT[value] = _INFLIGHT.get(value, 0) + 1
            else:
                remaining = _INFLIGHT.get(value, 0) - 1
                if remaining > 0:
                    _INFLIGHT[value] = remaining
                else:
                    _INFLIGHT.pop(value, None)


TRANSLATION_ACTIVE_KEYS = ("ok", "pending", "quota_exceeded", "failed", "timeout")


def has_translation(summary):
    return bool(summary) and any(
        int(summary.get(key) or 0) for key in TRANSLATION_ACTIVE_KEYS
    )


def _empty_summary(total=0):
    return {
        "total": total,
        "ok": 0,
        "pending": 0,
        "quota_exceeded": 0,
        "failed": 0,
        "timeout": 0,
        "skipped": 0,
        "absent": 0,
        "chars": 0,
        "enabled": True,
        "degraded_reason": None,
    }


def _summary(slots, hits, enabled, degraded_reason):
    result = _empty_summary(len(slots))
    result["enabled"] = bool(enabled)
    result["degraded_reason"] = degraded_reason
    for slot in slots:
        hit = hits.get(slot["slot_id"]) or {}
        status = hit.get("status")
        if status == STATUS_TIMEOUT:
            result["timeout"] += 1
        elif status in result:
            result[status] += 1
        result["chars"] += int(hit.get("chars") or 0)
    return result


def _cache_hit(batch_id, slot, engine, buckets, quota):
    value = text_hash(slot.get("source_text", ""))
    bucket = bucket_of(value)
    if not int(buckets.get(bucket) or 0):
        return None
    shard = repo.load_translation_shard(batch_id, bucket)
    entry = (shard.get("entries") or {}).get(value)
    if not isinstance(entry, dict):
        return None
    status = entry.get("status")
    if status != STATUS_OK:
        return {"status": status, "text": entry.get("text"), "chars": entry.get("chars")}
    if entry.get("engine") != engine:
        return {"status": STATUS_STALE}
    text = str(entry.get("text") or "")
    truncated = chars(text) > LIMITS["item"]
    if truncated:
        text = text[: LIMITS["item"]]
    size = chars(text)
    verdict = quota.consume(slot.get("kind"), size)
    repo.note_translation_cache(hit=bool(verdict["allowed"]))
    if not verdict["allowed"]:
        return {"status": STATUS_QUOTA_EXCEEDED, "quota_hit": verdict["hit"]}
    return {
        "status": STATUS_OK,
        "text": text,
        "chars": size,
        "truncated": truncated,
        "engine": engine,
    }


def plan(kind, slots, budget=None, batch_id=None):
    ordered = plan_order(slots or [])
    gate = config_service.translation_gate()
    enabled = bool(gate.get("enabled"))
    if not enabled:
        hits = {slot["slot_id"]: {"status": STATUS_ABSENT} for slot in ordered}
        return {
            "kind": kind,
            "slots": ordered,
            "hits": hits,
            "summary": _summary(ordered, hits, False, None),
        }
    register_slots(batch_id, ordered)
    buckets = {}
    if batch_id:
        buckets = dict(repo.load_translation_index(batch_id).get("buckets") or {})
    engine = _engine_id()
    quota = DisplayQuota()
    hits = {}
    for slot in ordered:
        slot_id = slot["slot_id"]
        source = slot.get("source_text")
        src_lang = slot.get("src_lang") or detect_source_lang(source)
        if not should_translate(source, src_lang):
            hits[slot_id] = {"status": STATUS_SKIPPED}
            continue
        value = text_hash(source)
        if _in_flight(value):
            hits[slot_id] = {"status": STATUS_PENDING}
            continue
        found = _cache_hit(batch_id, slot, engine, buckets, quota) if batch_id else None
        if found is None or found.get("status") == STATUS_STALE:
            hits[slot_id] = {"status": STATUS_PENDING}
        else:
            hits[slot_id] = found
    return {
        "kind": kind,
        "slots": ordered,
        "hits": hits,
        "summary": _summary(ordered, hits, True, gate.get("degraded_reason")),
    }


def _validate_items(batch_id, items):
    if not isinstance(items, list) or not items:
        raise AppError("E_FIELD_INVALID", detail={"sub": "items_invalid"})
    with _REGISTRY_LOCK:
        registry = dict(_REGISTRY.get(str(batch_id)) or {})
    output = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise AppError("E_FIELD_INVALID", detail={"sub": "items_invalid"})
        slot_id = item.get("slot_id")
        source = item.get("source_text")
        given = item.get("text_hash")
        try:
            parsed = parse_slot_id(slot_id)
        except (TypeError, ValueError):
            raise AppError("E_FIELD_INVALID", detail={"sub": "unknown_slot"})
        if not isinstance(source, str) or not source.strip():
            raise AppError("E_FIELD_INVALID", detail={"sub": "items_invalid"})
        value = text_hash(normalize_source(source))
        if not isinstance(given, str) or given != value:
            raise AppError("E_FIELD_INVALID", detail={"sub": "hash_mismatch"})
        registered = registry.get(slot_id)
        if registered is None:
            raise AppError("E_FIELD_INVALID", detail={"sub": "unknown_slot"})
        if registered.get("text_hash") != value:
            raise AppError("E_FIELD_INVALID", detail={"sub": "hash_mismatch"})
        output.append(
            {
                "slot_id": slot_id,
                "kind": parsed["kind"],
                "source_text": source,
                "text_hash": value,
                "src_lang": detect_source_lang(source),
                "char_count": chars(source),
                "order": index,
            }
        )
    return output


def _write_entries(batch_id, entries):
    grouped = {}
    for entry in entries:
        grouped.setdefault(bucket_of(entry["text_hash"]), []).append(entry)
    for bucket, values in grouped.items():
        shard = repo.load_translation_shard(batch_id, bucket)
        current = shard.setdefault("entries", {})
        for entry in values:
            current[entry["text_hash"]] = entry
        repo.save_translation_shard(batch_id, bucket, shard)
    if grouped:
        repo.enforce_translation_cache_limits(batch_id)


def _record(batch_id, kind, summary, elapsed_ms, task_id, gate):
    try:
        repo.append_record(
            batch_id,
            {
                "type": "translation",
                "record_id": "tr_" + clock.now_iso().replace("-", "").replace(":", ""),
                "kind": kind,
                "lang_pair": "en->zh",
                "total": summary.get("total", 0),
                "ok": summary.get("ok", 0),
                "failed": summary.get("failed", 0),
                "timeout": summary.get("timeout", 0),
                "quota_exceeded": summary.get("quota_exceeded", 0),
                "chars": summary.get("chars", 0),
                "elapsed_ms": int(elapsed_ms),
                "degraded": gate.get("degraded_reason"),
                "task_id": task_id,
                "occurred_at": clock.now_iso(),
            },
        )
    except AppError as exc:
        logger.get_logger().warning(
            "translation_record_failed batch=%s code=%s", batch_id, exc.code
        )


def _quota_hit(budget):
    return "task_calls" if budget.used_calls >= budget.max_calls else "task_chars"


def fill(batch, target, items, task_id=None, retry=False):
    batch_id = batch["batch_id"] if isinstance(batch, dict) else str(batch)
    started = time.monotonic()
    gate = config_service.translation_gate()
    if not gate.get("enabled"):
        raise AppError("E_OFFLINE_BLOCKED", detail={"sub": "translation_disabled"})
    if not gate.get("available"):
        raise AppError("E_OFFLINE_BLOCKED", detail={"sub": "translate_offline"})
    clean = _validate_items(batch_id, items)
    total = sum(chars(item["source_text"]) for item in clean)
    if total > LIMITS["task_chars"]:
        raise AppError("E_FIELD_INVALID", detail={"sub": "too_large"})
    budget = TranslationBudget()
    quota = DisplayQuota()
    engine = _engine_id()
    buckets = dict(repo.load_translation_index(batch_id).get("buckets") or {})
    results = {}
    pending = []
    for item in clean:
        if not should_translate(item["source_text"], item["src_lang"]):
            results[item["slot_id"]] = {"status": STATUS_SKIPPED}
            continue
        if _in_flight(item["text_hash"]):
            results[item["slot_id"]] = {"status": STATUS_PENDING}
            continue
        slot = dict(item)
        found = _cache_hit(batch_id, slot, engine, buckets, quota)
        if found and found.get("status") == STATUS_OK:
            results[item["slot_id"]] = found
            continue
        if found and found.get("status") == STATUS_QUOTA_EXCEEDED:
            results[item["slot_id"]] = found
            continue
        pending.append(item)
    successes = []
    cfg = _model_cfg()
    while pending:
        take = []
        took = 0
        for item in pending:
            trial = take + [item]
            if took + item["char_count"] > LIMITS["request_chars"]:
                break
            if len(build_segments(trial)) > 2:
                break
            take = trial
            took += item["char_count"]
        if not take:
            item = pending.pop(0)
            results[item["slot_id"]] = {
                "status": STATUS_QUOTA_EXCEEDED,
                "quota_hit": "item",
            }
            continue
        if not budget.can_spend(took):
            hit = _quota_hit(budget)
            for item in pending:
                results[item["slot_id"]] = {
                    "status": STATUS_QUOTA_EXCEEDED,
                    "quota_hit": hit,
                }
            break
        budget.spend(took)
        payload = [
            {
                "id": index,
                "text": item["source_text"],
                "char_count": item["char_count"],
                "order": index,
            }
            for index, item in enumerate(take)
        ]
        _mark_in_flight([item["text_hash"] for item in take], True)
        try:
            call = llm_client.translate(
                cfg, payload, take[0]["src_lang"], TARGET_LANG
            )
        finally:
            _mark_in_flight([item["text_hash"] for item in take], False)
        if call.get("status") == "ok":
            for index, item in enumerate(take):
                text = (call.get("results") or {}).get(index)
                if not isinstance(text, str):
                    results[item["slot_id"]] = {"status": STATUS_FAILED}
                    continue
                valid, reason = validate_item(
                    item["source_text"], text, item["src_lang"]
                )
                if not valid:
                    results[item["slot_id"]] = {
                        "status": STATUS_FAILED,
                        "fail_reason": reason,
                    }
                    continue
                value = text.strip()
                truncated = chars(value) > LIMITS["item"]
                if truncated:
                    value = value[: LIMITS["item"]]
                size = chars(value)
                verdict = quota.consume(item["kind"], size)
                if not verdict["allowed"]:
                    results[item["slot_id"]] = {
                        "status": STATUS_QUOTA_EXCEEDED,
                        "quota_hit": verdict["hit"],
                    }
                    continue
                stamp = clock.now_iso()
                results[item["slot_id"]] = {
                    "status": STATUS_OK,
                    "text": value,
                    "chars": size,
                    "truncated": truncated,
                    "engine": engine,
                }
                successes.append(
                    {
                        "text_hash": item["text_hash"],
                        "src_lang": item["src_lang"],
                        "dst_lang": TARGET_LANG,
                        "text": value,
                        "status": STATUS_OK,
                        "engine": engine,
                        "chars": size,
                        "translated_at": stamp,
                        "last_used_at": stamp,
                    }
                )
        elif call.get("status") == "timeout":
            for item in take:
                results[item["slot_id"]] = {"status": STATUS_TIMEOUT}
        elif call.get("status") == "skipped":
            for item in take:
                results[item["slot_id"]] = {"status": STATUS_SKIPPED}
        else:
            for item in take:
                results[item["slot_id"]] = {
                    "status": STATUS_FAILED,
                    "error_sub": call.get("error_sub"),
                }
        pending = pending[len(take):]
    if successes:
        _write_entries(batch_id, successes)
    untranslated = [
        item["slot_id"] for item in clean if results.get(item["slot_id"], {}).get("status") != STATUS_OK
    ]
    summary = _empty_summary(len(clean))
    for item in clean:
        status = results.get(item["slot_id"], {}).get("status")
        if status in summary:
            summary[status] += 1
        summary["chars"] += int(results.get(item["slot_id"], {}).get("chars") or 0)
    _record(
        batch_id,
        clean[0]["kind"] if clean else "unknown",
        summary,
        (time.monotonic() - started) * 1000,
        task_id,
        gate,
    )
    return {
        "results": results,
        "budget": budget.snapshot(),
        "untranslated": untranslated,
    }


def _apply(item, hit):
    if not hit or hit.get("status") in (STATUS_ABSENT, STATUS_SKIPPED):
        return
    payload = {
        "status": hit.get("status"),
        "text": hit.get("text"),
        "chars": int(hit.get("chars") or 0),
        "engine": hit.get("engine"),
    }
    if hit.get("truncated"):
        payload["truncated"] = True
    item["translation"] = payload


def apply_to_card(card, planned):
    hits = planned.get("hits") or {}
    paper_id = (card.get("header") or {}).get("paper_id")
    for section in card.get("sections", []):
        name = section.get("name")
        for index, item in enumerate(section.get("items", [])):
            _apply(item, hits.get("card:{}:{}:{}".format(paper_id, name, index)))
    card["translation_summary"] = planned.get("summary")
    card["translation_enabled_at_gen"] = bool(
        (planned.get("summary") or {}).get("enabled", True)
    )
    return card


def apply_to_table(table, planned):
    hits = planned.get("hits") or {}
    table_id = table.get("table_id")
    for dimension, columns in (table.get("cells") or {}).items():
        for paper_id, cell in columns.items():
            _apply(
                cell,
                hits.get("table:{}:{}:{}".format(table_id, dimension, paper_id)),
            )
    for index, caveat in enumerate(table.get("caveats") or []):
        _apply(caveat, hits.get("table:{}:caveat:{}".format(table_id, index)))
    table["translation_summary"] = planned.get("summary")
    return table


def purge_batch_cache(batch_id, confirm=False):
    result = repo.purge_translation_cache(batch_id, confirm=confirm)
    logger.get_logger().info(
        "translation_cache_purged batch=%s entries=%s freed_bytes=%s",
        batch_id,
        result.get("entries", 0),
        result.get("freed_bytes", 0),
    )
    return {
        "batch_id": batch_id,
        "purged_entries": int(result.get("entries", 0)),
        "freed_bytes": int(result.get("freed_bytes", 0)),
    }