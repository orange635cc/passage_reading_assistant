"""批次生命周期服务。"""

import os
import shutil

from core import naming
from infra import clock
from infra.errors import AppError
from infra.store import paths, quota
from infra.writer import WRITER

from . import repo


def create_batch(topic):
    topic = (topic or "").strip()
    if not (1 <= len(topic) <= 50):
        raise AppError("E_BATCH_LIMIT", detail="主题长度需为 1-50 字")
    if quota.level() == "blocked":
        raise AppError("E_STORAGE_QUOTA", detail="存储已达阻断线")

    def create():
        batch_id = naming.batch_id()
        directory = paths.batch_dir(batch_id)
        os.makedirs(directory, exist_ok=True)
        for sub in ("papers", "cards", "tables", "records"):
            os.makedirs(os.path.join(directory, sub), exist_ok=True)
        batch = {
            "batch_id": batch_id,
            "topic": topic,
            "status": "creating",
            "created_at": clock.now_iso(),
            "format_version": 1,
            "papers": [],
        }
        repo.save_batch(batch)
        return batch

    batch = WRITER.run_sync(create)
    quota.invalidate()
    return {
        "batch_id": batch["batch_id"],
        "topic": topic,
        "status": "creating",
        "paper_count": 0,
    }


def list_batches():
    output = []
    for batch in repo.list_batches():
        output.append(
            {
                "batch_id": batch["batch_id"],
                "topic": batch.get("topic"),
                "status": batch.get("status"),
                "created_at": batch.get("created_at"),
                "updated_at": batch.get("updated_at") or batch.get("created_at"),
                "paper_count": len(batch.get("papers", [])),
            }
        )
    return output


def get_batch(batch_id):
    return repo.load_batch(batch_id)


def delete_batch(batch_id, confirm=False):
    if not confirm:
        raise AppError("E_CONFIRM_REQUIRED", detail="删除批次需要 confirm:true")
    repo.load_batch(batch_id)

    def delete():
        shutil.rmtree(paths.batch_dir(batch_id), ignore_errors=True)

    WRITER.run_sync(delete)
    quota.invalidate()
    return {"deleted": batch_id}


def recompute_status(batch):
    papers = batch.get("papers", [])
    if any(paper.get("status") == "readable" for paper in papers):
        batch["status"] = "ready"
    elif papers:
        batch["status"] = "partial"
    else:
        batch["status"] = "creating"
    return batch


def find_paper(batch, paper_id):
    for paper in batch.get("papers", []):
        if paper.get("paper_id") == paper_id:
            return paper
    return None


def readable_ids(batch):
    return [paper["paper_id"] for paper in batch.get("papers", []) if paper.get("status") == "readable"]