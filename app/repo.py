"""应用层仓储：批次、论文、段落、卡片、表格与记录的读写。"""

import json
import os
import re

from core.lang import detect_paragraph_lang
from infra import clock, logger
from infra.errors import AppError
from infra.store import atomic, jsonio, jsonl, paths
from infra.writer import WRITER

SHARD_PAGES = 10

TRANSLATION_FORMAT_VERSION = 1
TRANSLATION_BATCH_LIMIT_BYTES = 20 * 1024 * 1024
TRANSLATION_WORKSPACE_LIMIT_BYTES = 200 * 1024 * 1024
_BUCKET_RE = re.compile(r"^[0-9a-f]{2}$")
_TRANSLATION_COUNTERS = {"hits": 0, "misses": 0, "evicted": 0}


def read_json_abs(path, default=None):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json_abs(path, obj):
    data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return atomic.atomic_write_bytes(path, data)


def batch_file(bid):
    return os.path.join(paths.batch_dir(bid), "batch.json")


def load_batch(bid):
    data = read_json_abs(batch_file(bid))
    if data is None:
        raise AppError("E_NOT_FOUND", detail="批次不存在")
    return data


def save_batch(batch):
    def _write():
        # r11：批次内容结构最近变化时间（论文增删/解析状态推进等，凡经
        # 本函数落盘的写入点统一维护；卡片/对比表生成写独立目录不触碰
        # batch.json、不刷新该字段——语义边界见 tasks.md 1.1 登记）
        batch["updated_at"] = clock.now_iso()
        return write_json_abs(batch_file(batch["batch_id"]), batch)

    return WRITER.run_sync(_write)


def list_batches():
    root = os.path.join(paths.data_dir(), "batches")
    if not os.path.isdir(root):
        return []
    result = []
    for name in os.listdir(root):
        if not name.startswith("b_"):
            continue
        try:
            data = read_json_abs(os.path.join(root, name, "batch.json"))
        except AppError:
            continue
        if data:
            result.append(data)
    result.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return result


def paper_dir(bid, pid):
    return paths.paper_dir(bid, pid)


def load_paper(bid, pid):
    data = read_json_abs(os.path.join(paper_dir(bid, pid), "meta.json"))
    if data is None:
        raise AppError("E_NOT_FOUND", detail="论文不存在")
    return data


def save_paper(bid, pid, meta):
    return WRITER.run_sync(
        lambda: write_json_abs(os.path.join(paper_dir(bid, pid), "meta.json"), meta)
    )


def save_progress(bid, pid, progress):
    return WRITER.run_sync(
        lambda: write_json_abs(os.path.join(paper_dir(bid, pid), "progress.json"), progress)
    )


def load_progress(bid, pid):
    return read_json_abs(os.path.join(paper_dir(bid, pid), "progress.json"), default={})


def save_paragraphs(bid, pid, paragraphs, page_count):
    def write():
        directory = paper_dir(bid, pid)
        os.makedirs(directory, exist_ok=True)
        shards = {}
        for paragraph in paragraphs:
            shard = (int(paragraph.get("page", 1)) - 1) // SHARD_PAGES
            shards.setdefault(shard, []).append(paragraph)
        for shard, items in shards.items():
            payload = "".join(
                json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n" for item in items
            ).encode("utf-8")
            atomic.atomic_write_bytes(os.path.join(directory, "paragraphs-{}.jsonl".format(shard)), payload)
        per_page = {}
        for paragraph in paragraphs:
            page = int(paragraph.get("page", 1))
            per_page[page] = per_page.get(page, 0) + 1
        index = {
            "format_version": 1,
            "paper_id": pid,
            "page_count": page_count,
            "total_paragraphs": len(paragraphs),
            "per_page": [per_page.get(page, 0) for page in range(1, page_count + 1)],
            "shard_count": (len(shards) or 1),
            "build_at": clock.now_iso(),
        }
        write_json_abs(os.path.join(directory, "index.json"), index)
        return index

    return WRITER.run_sync(write)


def load_index(bid, pid):
    return read_json_abs(os.path.join(paper_dir(bid, pid), "index.json"), default={})


def load_paragraphs(bid, pid):
    index = load_index(bid, pid)
    shard_count = int(index.get("shard_count") or 0)
    directory = paper_dir(bid, pid)
    if shard_count <= 0:
        files = [
            name
            for name in os.listdir(directory) if name.startswith("paragraphs-") and name.endswith(".jsonl")
        ] if os.path.isdir(directory) else []
        shard_count = len(files)
    output = []
    for shard in range(shard_count):
        output.extend(jsonl.read_all(os.path.join(directory, "paragraphs-{}.jsonl".format(shard))))
    return output


def clear_paragraphs(bid, pid):
    def clear():
        directory = paper_dir(bid, pid)
        if not os.path.isdir(directory):
            return
        for name in os.listdir(directory):
            if name.startswith("paragraphs-") and name.endswith(".jsonl"):
                try:
                    os.remove(os.path.join(directory, name))
                except OSError:
                    pass

    return WRITER.run_sync(clear)


def cards_dir(bid):
    return os.path.join(paths.batch_dir(bid), "cards")


def list_cards(bid):
    directory = cards_dir(bid)
    if not os.path.isdir(directory):
        return []
    output = []
    for name in os.listdir(directory):
        if name.endswith(".json"):
            data = read_json_abs(os.path.join(directory, name))
            if data:
                output.append(data)
    return output


def save_card(bid, card):
    return WRITER.run_sync(
        lambda: write_json_abs(os.path.join(cards_dir(bid), card["card_id"] + ".json"), card)
    )


def tables_dir(bid):
    return os.path.join(paths.batch_dir(bid), "tables")


def list_tables(bid):
    directory = tables_dir(bid)
    if not os.path.isdir(directory):
        return []
    output = []
    for name in os.listdir(directory):
        if name.endswith(".json"):
            data = read_json_abs(os.path.join(directory, name))
            if data:
                output.append(data)
    return output


def save_table(bid, table):
    return WRITER.run_sync(
        lambda: write_json_abs(os.path.join(tables_dir(bid), table["table_id"] + ".json"), table)
    )


def append_record(bid, record):
    def append():
        month = clock.now_iso()[:7].replace("-", "")
        directory = os.path.join(paths.batch_dir(bid), "records")
        os.makedirs(directory, exist_ok=True)
        jsonl.append_line(os.path.join(directory, month + ".jsonl"), record)

    return WRITER.run_sync(append)


def read_records(bid, record_type=None, limit=200):
    directory = os.path.join(paths.batch_dir(bid), "records")
    if not os.path.isdir(directory):
        return []
    output = []
    for name in sorted(os.listdir(directory)):
        if name.endswith(".jsonl"):
            for item in jsonl.read_all(os.path.join(directory, name)):
                if record_type and item.get("type") != record_type:
                    continue
                output.append(item)
    output.sort(key=lambda item: item.get("occurred_at", ""), reverse=True)
    return output[:limit]


class PaperContext:
    def __init__(self, batch):
        self.batch = batch
        self.batch_id = batch["batch_id"]
        self._papers = {paper["paper_id"]: paper for paper in batch.get("papers", [])}
        self._paragraphs = {}
        self._positions = {}
        self._langs = {}

    def is_readable(self, paper_id):
        paper = self._papers.get(paper_id)
        return bool(paper and paper.get("status") == "readable")

    def page_count(self, paper_id):
        paper = self._papers.get(paper_id) or {}
        return int(paper.get("pages") or paper.get("page_count") or 0)

    def paragraphs(self, paper_id):
        if paper_id not in self._paragraphs:
            self._paragraphs[paper_id] = load_paragraphs(self.batch_id, paper_id)
        return self._paragraphs[paper_id]

    def paragraph(self, paper_id, page, para):
        mapping = self._positions.get(paper_id)
        if mapping is None:
            mapping = {}
            for item in self.paragraphs(paper_id):
                mapping[(int(item.get("page", 0)), int(item.get("para", 0)))] = item.get("text", "")
            self._positions[paper_id] = mapping
        return mapping.get((page, para))

    def paragraph_lang(self, paper_id, paragraph):
        key = (
            paper_id,
            int(paragraph.get("page", 0)),
            int(paragraph.get("para", 0)),
        )
        if key not in self._langs:
            value = paragraph.get("lang")
            if not value:
                value = detect_paragraph_lang(paragraph.get("text", ""))
            self._langs[key] = value
        return self._langs[key]


def build_context(batch):
    return PaperContext(batch)

def note_translation_cache(hit=None, evicted=0):
    if hit is True:
        _TRANSLATION_COUNTERS["hits"] += 1
    elif hit is False:
        _TRANSLATION_COUNTERS["misses"] += 1
    if evicted:
        _TRANSLATION_COUNTERS["evicted"] += int(evicted)
    return dict(_TRANSLATION_COUNTERS)


def translation_shard_path(bid, bucket):
    value = str(bucket or "").lower()
    if not _BUCKET_RE.match(value):
        raise AppError("E_PATH_FORBIDDEN", detail=str(bucket))
    return os.path.join(paths.translations_dir(bid), "shards", value + ".json")


def translation_index_path(bid):
    return os.path.join(paths.translations_dir(bid), "index.json")


def _empty_shard(bucket):
    return {"format_version": TRANSLATION_FORMAT_VERSION, "bucket": bucket, "entries": {}}


def load_translation_shard(bid, bucket):
    value = str(bucket or "").lower()
    if not _BUCKET_RE.match(value):
        raise AppError("E_PATH_FORBIDDEN", detail=str(bucket))
    data = read_json_abs(translation_shard_path(bid, value))
    if data is None:
        return _empty_shard(value)
    if (
        not isinstance(data, dict)
        or data.get("format_version") != TRANSLATION_FORMAT_VERSION
        or not isinstance(data.get("entries"), dict)
    ):
        logger.get_logger().warning(
            "translation_cache_corrupt batch=%s bucket=%s", bid, value
        )
        return _empty_shard(value)
    return data


def save_translation_shard(bid, bucket, shard):
    value = str(bucket or "").lower()
    if not _BUCKET_RE.match(value):
        raise AppError("E_PATH_FORBIDDEN", detail=str(bucket))
    payload_obj = dict(shard or {})
    payload_obj["format_version"] = TRANSLATION_FORMAT_VERSION
    payload_obj["bucket"] = value
    if not isinstance(payload_obj.get("entries"), dict):
        payload_obj["entries"] = {}

    def write():
        target = translation_shard_path(bid, value)
        previous = read_json_abs(target)
        previous_count = 0
        previous_bytes = 0
        if isinstance(previous, dict) and isinstance(previous.get("entries"), dict):
            previous_count = len(previous["entries"])
            previous_bytes = len(
                json.dumps(previous, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            )
        payload = json.dumps(
            payload_obj, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        atomic.atomic_write_bytes(target, payload)
        index = load_translation_index(bid)
        buckets = dict(index.get("buckets") or {})
        count = len(payload_obj["entries"])
        if count:
            buckets[value] = count
        else:
            buckets.pop(value, None)
        index.update(
            {
                "entries": max(0, int(index.get("entries") or 0) - previous_count + count),
                "bytes": max(0, int(index.get("bytes") or 0) - previous_bytes + len(payload)),
                "buckets": buckets,
                "last_used_at": clock.now_iso(),
            }
        )
        index["quota"] = {
            "max_bytes": TRANSLATION_BATCH_LIMIT_BYTES,
            "used_bytes": int(index["bytes"]),
        }
        try:
            atomic.atomic_write_bytes(
                translation_index_path(bid),
                json.dumps(index, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
            )
        except AppError as exc:
            logger.get_logger().warning(
                "translation_index_write_failed batch=%s detail=%s", bid, exc.code
            )
        return payload_obj

    return WRITER.run_sync(write)


def _empty_index(bid):
    return {
        "format_version": TRANSLATION_FORMAT_VERSION,
        "batch_id": bid,
        "entries": 0,
        "bytes": 0,
        "buckets": {},
        "engine": "",
        "last_used_at": None,
        "last_evicted_at": None,
        "quota": {"max_bytes": TRANSLATION_BATCH_LIMIT_BYTES, "used_bytes": 0},
    }


def load_translation_index(bid):
    data = read_json_abs(translation_index_path(bid))
    if not isinstance(data, dict) or data.get("format_version") != TRANSLATION_FORMAT_VERSION:
        return _empty_index(bid)
    result = _empty_index(bid)
    result.update(
        {
            "entries": int(data.get("entries") or 0),
            "bytes": int(data.get("bytes") or 0),
            "buckets": dict(data.get("buckets") or {}),
            "engine": str(data.get("engine") or ""),
            "last_used_at": data.get("last_used_at"),
            "last_evicted_at": data.get("last_evicted_at"),
        }
    )
    result["quota"] = {
        "max_bytes": TRANSLATION_BATCH_LIMIT_BYTES,
        "used_bytes": result["bytes"],
    }
    return result


def save_translation_index(bid, index):
    payload_obj = _empty_index(bid)
    payload_obj.update(dict(index or {}))
    payload_obj["format_version"] = TRANSLATION_FORMAT_VERSION
    payload_obj["batch_id"] = bid
    payload_obj["quota"] = {
        "max_bytes": TRANSLATION_BATCH_LIMIT_BYTES,
        "used_bytes": int(payload_obj.get("bytes") or 0),
    }
    data = json.dumps(payload_obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return WRITER.run_sync(lambda: atomic.atomic_write_bytes(translation_index_path(bid), data))


def _list_shard_buckets(bid):
    directory = os.path.join(paths.translations_dir(bid), "shards")
    if not os.path.isdir(directory):
        return []
    return sorted(
        name[:-5]
        for name in os.listdir(directory)
        if name.endswith(".json") and _BUCKET_RE.match(name[:-5])
    )


def _scan_batch(bid):
    entries = 0
    size = 0
    buckets = {}
    last_used = None
    directory = os.path.join(paths.translations_dir(bid), "shards")
    for bucket in _list_shard_buckets(bid):
        full = os.path.join(directory, bucket + ".json")
        try:
            size += os.path.getsize(full)
        except OSError:
            pass
        data = load_translation_shard(bid, bucket)
        count = len(data.get("entries") or {})
        if count:
            buckets[bucket] = count
            entries += count
        for item in (data.get("entries") or {}).values():
            stamp = str(item.get("last_used_at") or "")
            if stamp and (last_used is None or stamp > last_used):
                last_used = stamp
    return entries, size, buckets, last_used


def translation_cache_stats(bid=None):
    counters = dict(_TRANSLATION_COUNTERS)
    hits = counters["hits"]
    misses = counters["misses"]
    total = hits + misses
    base = {
        "hits": hits,
        "misses": misses,
        "hit_rate": round(hits / float(total), 4) if total else 0.0,
        "evicted": counters["evicted"],
    }
    if bid:
        entries, size, buckets, last_used = _scan_batch(bid)
        base.update(
            {
                "batch_id": bid,
                "entries": entries,
                "bytes": size,
                "buckets": buckets,
                "last_used_at": last_used,
                "quota": {
                    "max_bytes": TRANSLATION_BATCH_LIMIT_BYTES,
                    "used_bytes": size,
                },
            }
        )
        return base
    root = os.path.join(paths.data_dir(), "batches")
    by_batch = {}
    total_entries = 0
    total_bytes = 0
    last_used = None
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        if not name.startswith("b_"):
            continue
        entries, size, _buckets, batch_last = _scan_batch(name)
        by_batch[name] = {
            "entries": entries,
            "bytes": size,
            "last_used_at": batch_last,
        }
        total_entries += entries
        total_bytes += size
        if batch_last and (last_used is None or batch_last > last_used):
            last_used = batch_last
    base.update(
        {
            "entries": total_entries,
            "bytes": total_bytes,
            "last_used_at": last_used,
            "by_batch": by_batch,
            "quota": {
                "max_bytes": TRANSLATION_WORKSPACE_LIMIT_BYTES,
                "used_bytes": total_bytes,
            },
        }
    )
    return base


def _evict_batch_entries(bid, max_bytes):
    buckets = _list_shard_buckets(bid)
    if not buckets:
        return {"evicted": 0, "freed_bytes": 0}
    directory = os.path.join(paths.translations_dir(bid), "shards")
    total = 0
    rows = []
    shards = {}
    for bucket in buckets:
        full = os.path.join(directory, bucket + ".json")
        try:
            total += os.path.getsize(full)
        except OSError:
            pass
        data = load_translation_shard(bid, bucket)
        shards[bucket] = data
        for key, item in (data.get("entries") or {}).items():
            measured = len(
                json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            ) + 1
            rows.append((str(item.get("last_used_at") or ""), bucket, key, measured))
    if total <= max_bytes:
        return {"evicted": 0, "freed_bytes": 0}
    rows.sort()
    removed = {}
    freed = 0
    for _stamp, bucket, key, measured in rows:
        if total - freed <= max_bytes:
            break
        removed.setdefault(bucket, []).append(key)
        freed += measured
    if not removed:
        return {"evicted": 0, "freed_bytes": 0}

    def apply():
        for bucket, keys in removed.items():
            data = shards[bucket]
            for key in keys:
                data.get("entries", {}).pop(key, None)
            payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            atomic.atomic_write_bytes(os.path.join(directory, bucket + ".json"), payload)
        _rebuild_index(bid)

    WRITER.run_sync(apply)
    count = sum(len(keys) for keys in removed.values())
    note_translation_cache(evicted=count)
    logger.get_logger().info(
        "translation_cache_evict scope=batch batch=%s evicted=%s freed_bytes=%s",
        bid,
        count,
        freed,
    )
    return {"evicted": count, "freed_bytes": freed}


def _rebuild_index(bid):
    entries, size, buckets, last_used = _scan_batch(bid)
    index = _empty_index(bid)
    index.update(
        {
            "entries": entries,
            "bytes": size,
            "buckets": buckets,
            "last_used_at": last_used,
            "last_evicted_at": clock.now_iso(),
        }
    )
    atomic.atomic_write_bytes(
        translation_index_path(bid),
        json.dumps(index, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
    )
    return index


def enforce_translation_cache_limits(bid=None):
    purged = []
    freed = 0
    evicted = 0
    if bid:
        result = _evict_batch_entries(bid, TRANSLATION_BATCH_LIMIT_BYTES)
        return {"scope": "batch", "evicted": result["evicted"],
                "freed_bytes": result["freed_bytes"], "purged_batches": purged}
    stats = translation_cache_stats()
    if int(stats.get("bytes") or 0) > TRANSLATION_WORKSPACE_LIMIT_BYTES:
        rows = []
        for name, info in (stats.get("by_batch") or {}).items():
            rows.append((str(info.get("last_used_at") or ""), name, int(info.get("bytes") or 0)))
        rows.sort(key=lambda row: row[0])
        remaining = int(stats.get("bytes") or 0)

        def purge(targets, current):
            for _stamp, name, size in targets:
                if current <= TRANSLATION_WORKSPACE_LIMIT_BYTES:
                    break
                directory = paths.translations_dir(name)
                if os.path.isdir(directory):
                    for root, dirs, files in os.walk(directory):
                        for filename in files:
                            full = os.path.join(root, filename)
                            try:
                                os.remove(full)
                            except OSError:
                                pass
                        for child in dirs:
                            try:
                                os.rmdir(os.path.join(root, child))
                            except OSError:
                                pass
                purged.append(name)
                current -= size
            return current

        remaining = WRITER.run_sync(lambda: purge(rows, remaining))
        freed = int(stats.get("bytes") or 0) - remaining
        logger.get_logger().info(
            "translation_cache_evict scope=workspace purged=%s freed_bytes=%s",
            purged,
            freed,
        )
    root = os.path.join(paths.data_dir(), "batches")
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        if not name.startswith("b_"):
            continue
        result = _evict_batch_entries(name, TRANSLATION_BATCH_LIMIT_BYTES)
        evicted += result["evicted"]
        freed += result["freed_bytes"]
    return {
        "scope": "workspace",
        "evicted": evicted,
        "freed_bytes": freed,
        "purged_batches": purged,
    }


def purge_translation_cache(bid, confirm=False):
    from . import batch_service

    batch_service.get_batch(bid)
    if not confirm:
        raise AppError("E_CONFIRM_REQUIRED", detail="清理译文需要 confirm:true")
    directory = paths.translations_dir(bid)
    freed = 0
    entries = 0
    if os.path.isdir(directory):
        for root, _dirs, files in os.walk(directory):
            for filename in files:
                full = os.path.join(root, filename)
                try:
                    freed += os.path.getsize(full)
                except OSError:
                    pass
                if filename.endswith(".json") and filename != "index.json":
                    data = read_json_abs(full)
                    if isinstance(data, dict) and isinstance(data.get("entries"), dict):
                        entries += len(data["entries"])

    def remove():
        import shutil

        shutil.rmtree(directory, ignore_errors=True)

    WRITER.run_sync(remove)
    return {"batch_id": bid, "freed_bytes": freed, "entries": entries}