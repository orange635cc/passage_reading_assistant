"""工作区容量、清理与备份编排。"""

import json
import os
import shutil
import threading

from infra import clock
from infra.errors import AppError
from infra.store import atomic, backup, jsonl, paths, quota
from infra.writer import WRITER

from . import batch_service, lexicon_service, repo, tasks

BACKUP_LIMIT_BYTES = 1024 * 1024 * 1024
STRATEGIES = ("replace", "merge")


def storage_snapshot():
    used = quota.usage()
    topics = {
        batch["batch_id"]: batch.get("topic", "") for batch in repo.list_batches()
    }
    items = []
    for info in quota.by_batch():
        bid = info["batch_id"]
        items.append(
            {
                "batch_id": bid,
                "topic": topics.get(bid, ""),
                "bytes": int(info.get("bytes", 0)),
                "paper_count": int(info.get("paper_count", 0)),
            }
        )
    items.sort(key=lambda item: item["bytes"], reverse=True)
    limit = quota.LIMIT_BYTES
    return {
        "used_bytes": used,
        "limit_bytes": limit,
        "ratio": round(used / float(limit), 4) if limit else 0.0,
        "level": quota.level(),
        "by_batch": items,
        "logs_bytes": quota.logs_bytes(),
        "quarantine_bytes": quota.quarantine_bytes(),
        "disk_free_bytes": quota.disk_free(),
        "translation_cache": repo.translation_cache_stats(),
        "cached_at": clock.now_iso(),
    }


def cleanup_batch(batch_id, confirm=False):
    if not confirm:
        raise AppError("E_CONFIRM_REQUIRED", detail="清理批次需要 confirm:true")
    repo.load_batch(batch_id)
    freed = quota.batch_bytes(batch_id)

    def cleanup():
        shutil.rmtree(paths.batch_dir(batch_id), ignore_errors=True)

    WRITER.run_sync(cleanup)
    quota.invalidate()
    return {"deleted": batch_id, "freed_bytes": freed}


def _match_record(item, record_type, since, until):
    if record_type and item.get("type") != record_type:
        return False
    occurred = str(item.get("occurred_at") or "")
    if since and occurred < since:
        return False
    if until and occurred > until:
        return False
    return True


def _normalize_bound(value, end_of_day=False):
    if not value:
        return None
    text = str(value).strip()
    if len(text) == 10:
        return text + ("T23:59:59" if end_of_day else "T00:00:00")
    return text


def _records_dir(batch_id):
    return os.path.join(paths.batch_dir(batch_id), "records")


def delete_records(batch_id=None, record_type=None, since=None, until=None, confirm=False):
    if not confirm:
        raise AppError("E_CONFIRM_REQUIRED", detail="删除记录需要 confirm:true")
    since_value = _normalize_bound(since)
    until_value = _normalize_bound(until, end_of_day=True)

    def purge():
        if batch_id:
            targets = [repo.load_batch(batch_id)["batch_id"]]
        else:
            targets = [batch["batch_id"] for batch in repo.list_batches()]
        deleted = 0
        affected = []
        for bid in targets:
            directory = _records_dir(bid)
            if not os.path.isdir(directory):
                continue
            batch_deleted = 0
            for name in sorted(os.listdir(directory)):
                if not name.endswith(".jsonl"):
                    continue
                full = os.path.join(directory, name)
                items = jsonl.read_all(full)
                kept = [
                    item
                    for item in items
                    if not _match_record(item, record_type, since_value, until_value)
                ]
                removed = len(items) - len(kept)
                if not removed:
                    continue
                if kept:
                    payload = "".join(
                        json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n"
                        for item in kept
                    ).encode("utf-8")
                    atomic.atomic_write_bytes(full, payload)
                else:
                    try:
                        os.remove(full)
                    except OSError:
                        pass
                batch_deleted += removed
            if batch_deleted:
                deleted += batch_deleted
                affected.append({"batch_id": bid, "deleted": batch_deleted})
        return {"deleted": deleted, "by_batch": affected}

    result = WRITER.run_sync(purge)
    quota.invalidate()
    return result


def _inside_data_dir(target):
    root = os.path.realpath(paths.data_dir())
    resolved = os.path.realpath(os.path.abspath(os.fspath(target)))
    return resolved == root or resolved.startswith(root + os.sep)


def export_backup(target_path):
    if not target_path or not isinstance(target_path, str):
        raise AppError("E_FIELD_INVALID", detail="导出路径不能为空")
    if _inside_data_dir(target_path):
        raise AppError("E_PATH_FORBIDDEN", detail="导出路径不能位于数据目录内部")
    if quota.usage() > BACKUP_LIMIT_BYTES:
        raise AppError("E_FILE_SIZE", detail="工作区数据超过 1 GB，无法整体导出")
    task = tasks.create_task("backup_export")

    def job():
        try:
            def progress(done, total):
                tasks.update_progress(task["task_id"], {"done": done, "total": total})

            result = backup.export_zip(target_path, on_progress=progress)
            tasks.set_result(task["task_id"], "completed", result=result)
        except AppError as exc:
            tasks.set_result(task["task_id"], "failed", exc.to_payload())
        except Exception as exc:  # noqa: BLE001
            error = AppError("E_WRITE_FAILED", detail=str(exc))
            tasks.set_result(task["task_id"], "failed", error.to_payload())

    threading.Thread(target=job, name="backup-export", daemon=True).start()
    return {"task_id": task["task_id"], "status": "pending"}


def import_backup(source_path, strategy="merge", confirm=False):
    if not confirm:
        raise AppError("E_CONFIRM_REQUIRED", detail="导入备份会覆盖数据，需要 confirm:true")
    if not source_path or not isinstance(source_path, str):
        raise AppError("E_FIELD_INVALID", detail="备份路径不能为空")
    if strategy not in STRATEGIES:
        raise AppError("E_FIELD_INVALID", detail="strategy 只能为 replace 或 merge")
    if not os.path.isfile(source_path):
        raise AppError("E_NOT_FOUND", detail="备份文件不存在")
    task = tasks.create_task("backup_import")

    def job():
        try:
            tasks.update_progress(task["task_id"], {"stage": "validating"})

            def run_import():
                before_version = lexicon_service.stats()["version"]
                imported = backup.import_zip(source_path, strategy=strategy)
                if imported.get("lexicon_imported"):
                    imported["lexicon_version"] = lexicon_service.bump_after_import(
                        before_version
                    )["version"]
                batches = repo.list_batches()
                imported.update(
                    {
                        "batches": len(batches),
                        "papers": sum(len(batch.get("papers", [])) for batch in batches),
                    }
                )
                return imported

            result = WRITER.run_sync(run_import)
            quota.invalidate()
            tasks.set_result(task["task_id"], "completed", result=result)
        except AppError as exc:
            tasks.set_result(task["task_id"], "failed", exc.to_payload())
        except Exception as exc:  # noqa: BLE001
            error = AppError("E_BACKUP_INCOMPATIBLE", detail=str(exc))
            tasks.set_result(task["task_id"], "failed", error.to_payload())

    threading.Thread(target=job, name="backup-import", daemon=True).start()
    return {"task_id": task["task_id"], "status": "pending"}