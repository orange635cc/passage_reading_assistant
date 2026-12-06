"""论文入库编排：校验、去重、解析、落盘、失效联动。"""

import hashlib
import os
import shutil
import threading

from core import naming
from core.pdfread import extract_pdf
from core.pdfread.errors import PARSE_FAILED, PdfError
from infra import clock
from infra.errors import AppError
from infra.store import quota
from infra.writer import WRITER

from . import batch_service, meta_enrich_service, meta_service, repo, source_service, tasks

MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_PAPERS = 5
_RETRYABLE = {PARSE_FAILED}
_UNSUPPORTED_CODES = {"E_PARSE_UNSUPPORTED", "E_NO_TEXT_LAYER", "E_TEXT_UNREADABLE"}

REPARSE_NO_FILE_DETAIL = "本地不保存原文，需重新提供原 PDF 才能重建文本"
REPARSE_HINT = "该论文已存在；如需以当前版本解析器重建文本，可在论文详情中对原文件重新解析"


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _validate_upload(data, filename):
    name = (filename or "").lower()
    if not name.endswith(".pdf"):
        raise AppError("E_FILE_TYPE", detail="仅支持 .pdf 文件")
    if not bytes(data[:5]) == b"%PDF-":
        raise AppError("E_FILE_TYPE", detail="文件魔数不是 PDF")
    if len(data) > MAX_FILE_BYTES:
        raise AppError("E_FILE_SIZE", detail="单文件超过 50 MB")


def _prepare(batch_id, data, filename):
    batch = repo.load_batch(batch_id)
    _validate_upload(data, filename)
    digest = _sha256(data)
    for paper in batch.get("papers", []):
        if paper.get("sha256") == digest:
            if source_service.SOURCE_PDF_STORE_ENABLED and not source_service.has_source(
                batch_id, paper["paper_id"]
            ):
                try:
                    paper["source_pdf"] = source_service.save_source(
                        batch_id, paper["paper_id"], data, digest
                    )
                    repo.save_batch(batch)
                except AppError:
                    paper.setdefault("source_pdf", {"available": False})
            return {"duplicated": True, "paper": paper, "batch": batch, "sha256": digest}
    if len(batch.get("papers", [])) >= MAX_PAPERS:
        raise AppError("E_BATCH_LIMIT", detail="单批次最多 5 篇，请分批提交")
    quota.precheck(int(len(data) * 0.6) + 5 * 1024 * 1024, batch_id)
    used = {paper["paper_id"] for paper in batch.get("papers", [])}
    paper_id = None
    for index in range(1, MAX_PAPERS + 1):
        candidate = naming.paper_id(index)
        if candidate not in used:
            paper_id = candidate
            break
    if paper_id is None:
        raise AppError("E_BATCH_LIMIT", detail="单批次最多 5 篇")
    paper = {
        "paper_id": paper_id,
        "title": filename,
        "status": "parsing",
        "version": 1,
        "sha256": digest,
        "file_name": filename,
        "file_size": len(data),
        "page_count": 0,
        "pages": 0,
        "ingested_at": clock.now_iso(),
        "failure": None,
        "source_pdf": {"available": False},
    }
    os.makedirs(repo.paper_dir(batch_id, paper_id), exist_ok=True)
    if source_service.SOURCE_PDF_STORE_ENABLED:
        # 原文 + 解析中间产物的容量预检；不足则不入库（无半写）
        quota.precheck(len(data), batch_id)
        paper["source_pdf"] = source_service.save_source(batch_id, paper_id, data, digest)
    batch.setdefault("papers", []).append(paper)
    repo.save_batch(batch)
    quota.invalidate()
    repo.save_progress(
        batch_id,
        paper_id,
        {"status": "parsing", "page_done": 0, "total_pages": 0, "stage": "parsing", "retry": 0, "started_at": clock.now_iso()},
    )
    return {"duplicated": False, "paper": paper, "batch": batch, "sha256": digest}


def _parse_with_retry(batch_id, paper_id, data, filename, task_id):
    last_error = None
    for attempt in range(2):
        try:
            def progress(done, total, retry=attempt):
                WRITER.run_sync(
                    lambda: repo.save_progress(
                        batch_id,
                        paper_id,
                        {"status": "parsing", "page_done": done, "total_pages": total, "stage": "content", "retry": retry},
                    )
                )
                if task_id:
                    tasks.update_progress(task_id, {"page_done": done, "total_pages": total})

            return extract_pdf(data, filename, progress_cb=progress)
        except PdfError as exc:
            last_error = exc
            if exc.code not in _RETRYABLE:
                break
    raise last_error.to_app_error()


def _mark_failed(batch_id, paper_id, app_error):
    batch = repo.load_batch(batch_id)
    status = "unsupported" if app_error.code in _UNSUPPORTED_CODES else "failed"
    for paper in batch.get("papers", []):
        if paper["paper_id"] == paper_id:
            paper["status"] = status
            paper["failure"] = app_error.to_payload()
    batch_service.recompute_status(batch)
    repo.save_batch(batch)
    repo.save_progress(
        batch_id,
        paper_id,
        {"status": status, "stage": "failed", "failure": app_error.to_payload()},
    )


def _finish(batch_id, paper_id, data, filename, result, version):
    repo.save_paragraphs(batch_id, paper_id, result["paragraphs"], result["page_count"])
    meta = meta_enrich_service.extract_and_enrich(
        {"batch_id": batch_id},
        {"paper_id": paper_id, "file_name": filename},
        result["paragraphs"],
        filename,
    )
    current_batch = repo.load_batch(batch_id)
    current_paper = batch_service.find_paper(current_batch, paper_id) or {}
    source_pdf = dict(current_paper.get("source_pdf") or {})
    source_pdf["available"] = source_service.has_source(batch_id, paper_id)
    detail = {
        "format_version": 1,
        "paper_id": paper_id,
        "status": "readable",
        "version": version,
        "sha256": _sha256(data),
        "file_name": filename,
        "file_size": len(data),
        "page_count": result["page_count"],
        "has_text_layer": True,
        "printable_ratio": result.get("printable_ratio"),
        "language": result.get("language"),
        "layout_stats": result.get("layout_stats"),
        "ingested_at": clock.now_iso(),
        "failure": None,
        "meta": meta,
        "source_pdf": source_pdf,
    }
    repo.save_paper(batch_id, paper_id, detail)
    batch = repo.load_batch(batch_id)
    for paper in batch.get("papers", []):
        if paper["paper_id"] == paper_id:
            paper.update(
                {
                    "status": "readable",
                    "title": meta.get("title") or filename,
                    "page_count": result["page_count"],
                    "pages": result["page_count"],
                    "version": version,
                    "failure": None,
                }
            )
    batch_service.recompute_status(batch)
    repo.save_batch(batch)
    repo.save_progress(
        batch_id,
        paper_id,
        {"status": "readable", "page_done": result["page_count"], "total_pages": result["page_count"], "stage": "done"},
    )
    quota.invalidate()
    return detail


def _invalidate_dependents(batch_id, paper_id, reason):
    for card in repo.list_cards(batch_id):
        if card.get("header", {}).get("paper_id") == paper_id and card.get("status") == "valid":
            card["status"] = "invalidated"
            card["invalidated_reason"] = reason
            repo.save_card(batch_id, card)
    for table in repo.list_tables(batch_id):
        columns = table.get("columns", [])
        if any(column.get("paper_id") == paper_id for column in columns) and table.get("status") == "valid":
            table["status"] = "invalidated"
            table["invalidated_reason"] = reason
            repo.save_table(batch_id, table)


def ingest_async(batch_id, data, filename):
    prepared = WRITER.run_sync(lambda: _prepare(batch_id, data, filename))
    paper = prepared["paper"]
    if prepared["duplicated"]:
        return {
            "paper_id": paper["paper_id"],
            "duplicated": True,
            "status": paper.get("status"),
            "task_id": None,
            "reparse_hint": REPARSE_HINT,
        }
    task = tasks.create_task("ingest", paper["paper_id"])

    def job():
        try:
            tasks.update_progress(task["task_id"], {"stage": "parsing"})
            result = _parse_with_retry(batch_id, paper["paper_id"], data, filename, task["task_id"])
            WRITER.run_sync(
                lambda: _finish(
                    batch_id, paper["paper_id"], data, filename, result, paper["version"]
                )
            )
            tasks.set_result(task["task_id"], "completed")
        except AppError as exc:
            WRITER.run_sync(lambda: _mark_failed(batch_id, paper["paper_id"], exc))
            tasks.set_result(task["task_id"], "failed", exc.to_payload())
        except Exception as exc:  # noqa: BLE001
            error = AppError("E_PARSE_FAILED", detail=str(exc))
            WRITER.run_sync(lambda: _mark_failed(batch_id, paper["paper_id"], error))
            tasks.set_result(task["task_id"], "failed", error.to_payload())

    threading.Thread(target=job, name="ingest-" + paper["paper_id"], daemon=True).start()
    return {
        "paper_id": paper["paper_id"],
        "duplicated": False,
        "status": "parsing",
        "task_id": task["task_id"],
    }


def reparse(batch_id, paper_id, data=None, filename=None):
    batch = repo.load_batch(batch_id)
    paper = batch_service.find_paper(batch, paper_id)
    if paper is None:
        raise AppError("E_NOT_FOUND", detail="论文不存在")
    if data is None:
        raise AppError("E_FILE_TYPE", detail=REPARSE_NO_FILE_DETAIL)
    _validate_upload(data, filename or paper.get("file_name", "paper.pdf"))
    if source_service.SOURCE_PDF_STORE_ENABLED:
        source_service.save_source(batch_id, paper_id, data, _sha256(data))
    result = _parse_with_retry(batch_id, paper_id, data, filename or paper.get("file_name"), None)
    detail = WRITER.run_sync(
        lambda: _finish(
            batch_id,
            paper_id,
            data,
            filename or paper.get("file_name"),
            result,
            int(paper.get("version", 1)) + 1,
        )
    )
    WRITER.run_sync(lambda: _invalidate_dependents(batch_id, paper_id, "paper_reparsed"))
    return detail


def resume_interrupted(batch_id):
    batch = repo.load_batch(batch_id)
    resumed = []
    for paper in batch.get("papers", []):
        if paper.get("status") == "interrupted":
            resumed.append(paper["paper_id"])
    return {"resumed": resumed, "note": "请重新上传原文件以继续解析"}


def remove_paper(batch_id, paper_id, confirm=False):
    if not confirm:
        raise AppError("E_CONFIRM_REQUIRED", detail="移除论文需要 confirm:true")

    def remove():
        batch = repo.load_batch(batch_id)
        original = len(batch.get("papers", []))
        batch["papers"] = [paper for paper in batch.get("papers", []) if paper["paper_id"] != paper_id]
        if len(batch["papers"]) == original:
            raise AppError("E_NOT_FOUND", detail="论文不存在")
        batch_service.recompute_status(batch)
        repo.save_batch(batch)
        _invalidate_dependents(batch_id, paper_id, "paper_removed")
        shutil.rmtree(repo.paper_dir(batch_id, paper_id), ignore_errors=True)
        quota.invalidate()
        return {"removed": paper_id}

    return WRITER.run_sync(remove)