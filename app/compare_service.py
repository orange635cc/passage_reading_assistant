"""多篇论文对比表生成服务：4 维度 × N 列、出处与口径备注。"""

import threading

from core import anchor, columns, naming
from core.retrieval import excerpt, rank
from core.retrieval.tokenize import terms as split_terms
from core.evidence import content_paragraphs
from infra import clock
from infra.errors import AppError
from infra.writer import WRITER

from . import config_service, repo, tasks, translate_service

DIMENSIONS = ["method", "dataset", "metric", "conclusion"]
DIMENSION_LABELS = {"method": "方法", "dataset": "数据集", "metric": "指标", "conclusion": "结论"}

# r10 回滚开关：False 时 get_table 不重建翻译条目注册（故障一现象复现）
_REGISTER_ON_READ = True


def _validate(batch, paper_ids):
    if not isinstance(paper_ids, list) or len(paper_ids) < 2 or len(paper_ids) > 5:
        raise AppError("E_BATCH_LIMIT", detail="对比表需要 2-5 篇论文")
    if any(not isinstance(pid, str) for pid in paper_ids):
        raise AppError("E_FIELD_INVALID", detail="论文编号必须为字符串")
    if len(set(paper_ids)) != len(paper_ids):
        raise AppError("E_BATCH_LIMIT", detail="参与论文不能重复")
    readable = set()
    titles = {}
    for paper in batch.get("papers", []):
        if paper.get("status") == "readable":
            readable.add(paper["paper_id"])
            titles[paper["paper_id"]] = paper.get("title") or paper["paper_id"]
    for paper_id in paper_ids:
        if paper_id not in readable:
            raise AppError("E_PAPER_NOT_READY", detail="论文不可对比: " + paper_id)
    return titles


def _pick(batch, paper_id, dimension, context):
    paragraphs = content_paragraphs(context.paragraphs(paper_id))
    query = " ".join(columns.dimension_terms(dimension))
    ranked = rank.rank(paragraphs, split_terms(query))
    if not ranked:
        return {"text": "论文未提及", "state": "missing", "citations": [], "note": ""}
    paragraph = paragraphs[ranked[0]["index"]]
    quote = excerpt.clip(paragraph.get("text", ""), "", 200)
    anchor_obj = {"paper_id": paper_id, "page": paragraph["page"], "para": paragraph["para"], "quote": quote}
    valid, _rejected = anchor.verify_all([anchor_obj], context)
    if not valid:
        return {"text": "论文未提及", "state": "missing", "citations": [], "note": ""}
    return {"text": quote, "state": "present", "citations": valid, "note": ""}


def generate_table(batch, paper_ids, model_reading=False):
    if model_reading:
        from .model_reading import comparison
        return comparison(batch, paper_ids)
    def generate():
        batch_id = batch["batch_id"]
        titles = _validate(batch, paper_ids)
        context = repo.build_context(batch)
        cells = {}
        for dimension in DIMENSIONS:
            cells[dimension] = {}
            for paper_id in paper_ids:
                cells[dimension][paper_id] = _pick(batch, paper_id, dimension, context)
        caveats = []
        if all(cells[dimension][paper_id]["state"] == "missing" for dimension in DIMENSIONS for paper_id in paper_ids):
            caveats.append({"text": "所选论文在该批次的四个维度均未检索到明确内容。", "paper_ids": paper_ids})
        table = {
            "format_version": 1,
            "table_id": naming.table_id(),
            "status": "valid",
            "dimensions": DIMENSIONS,
            "columns": [{"paper_id": paper_id, "title_short": (titles.get(paper_id) or paper_id)[:40]} for paper_id in paper_ids],
            "rows": [{"dimension": dimension, "label": DIMENSION_LABELS[dimension]} for dimension in DIMENSIONS],
            "cells": cells,
            "caveats": caveats,
            "mode": "retrieval",
            "generated_at": clock.now_iso(),
            "source_versions": {paper_id: _paper_version(batch, paper_id) for paper_id in paper_ids},
        }
        repo.save_table(batch_id, table)
        planned = _plan_table(batch_id, table)
        if planned is not None and translate_service.has_translation(
            planned.get("summary")
        ):
            table = translate_service.apply_to_table(table, planned)
            repo.save_table(batch_id, table)
        repo.append_record(
            batch_id,
            {
                "type": "table",
                "record_id": naming.record_id(),
                "table_id": table["table_id"],
                "paper_ids": paper_ids,
                "occurred_at": table["generated_at"],
            },
        )
        return table

    return WRITER.run_sync(generate)


def _paper_version(batch, paper_id):
    for paper in batch.get("papers", []):
        if paper["paper_id"] == paper_id:
            return paper.get("version", 1)
    return 0


def _table_slots(table):
    """表格翻译条目构造（r10 纯函数：生成时注册与读取时重建共用）。

    owner=table_id、field=维度（caveat 时为 "caveat"）、index=paper_id
    或备注序号（4 段文法，DC-1/DC-3：table_id 入键，同批次多表并存
    互不覆盖）；零副作用。
    """
    slots = []
    order = 0
    table_id = table.get("table_id")
    for dimension in table.get("dimensions") or []:
        columns = (table.get("cells") or {}).get(dimension) or {}
        for column in table.get("columns") or []:
            paper_id = column.get("paper_id")
            cell = columns.get(paper_id) or {}
            slots.append(
                translate_service.make_slot(
                    "table",
                    table_id,
                    dimension,
                    cell.get("text", ""),
                    order,
                    index=paper_id,
                )
            )
            order += 1
    for index, caveat in enumerate(table.get("caveats") or []):
        slots.append(
            translate_service.make_slot(
                "table",
                table_id,
                "caveat",
                caveat.get("text", ""),
                order,
                index=index,
            )
        )
        order += 1
    return slots


def _plan_table(batch_id, table):
    slots = _table_slots(table)
    if not slots:
        return None
    return translate_service.plan("table", slots, batch_id=batch_id)


def _strip_translation(table):
    table.pop("translation_summary", None)
    for columns in (table.get("cells") or {}).values():
        for cell in columns.values():
            cell.pop("translation", None)
    for caveat in table.get("caveats") or []:
        caveat.pop("translation", None)
    return table


def generate_async(batch, paper_ids, model_reading=False):
    _validate(batch, paper_ids)
    task = tasks.create_task("compare", None)

    def job():
        try:
            tasks.update_progress(task["task_id"], {"stage": "generating"})
            latest = repo.load_batch(batch["batch_id"])
            table = generate_table(latest, paper_ids, **({"model_reading": True} if model_reading else {}))
            tasks.set_result(
                task["task_id"], "completed", result={"table_id": table["table_id"]}
            )
        except AppError as exc:
            tasks.set_result(task["task_id"], "failed", exc.to_payload())
        except Exception as exc:  # noqa: BLE001
            tasks.set_result(task["task_id"], "failed", {"code": "E_WRITE_FAILED", "message": str(exc)})

    threading.Thread(target=job, name="compare", daemon=True).start()
    return task["task_id"]


def get_table(batch_id, table_id):
    for table in repo.list_tables(batch_id):
        if table.get("table_id") == table_id:
            if not config_service.translation_gate().get("enabled"):
                return _strip_translation(table)
            # r10：读取时重建翻译条目注册（与 get_card 同口径，TR-1/TR-6）；
            # 复用生成时同一纯函数 _table_slots（口径等价，DC-3），table_id
            # 入键使同批次多表注册并存互不覆盖（TR-3 表格侧）。
            if _REGISTER_ON_READ:
                translate_service.register_slots(batch_id, _table_slots(table))
            return table
    raise AppError("E_NOT_FOUND", detail="对比表不存在")


def export_table(batch_id, table_id):
    table = get_table(batch_id, table_id)
    columns_list = table.get("columns", [])
    lines = ["# 对比表 {}".format(table_id), ""]
    header = "| 维度 | " + " | ".join(column.get("paper_id", "") for column in columns_list) + " |"
    lines.append(header)
    lines.append("| --- | " + " | ".join("---" for _ in columns_list) + " |")
    for row in table.get("rows", []):
        dimension = row["dimension"]
        cells = table.get("cells", {}).get(dimension, {})
        row_cells = []
        for column in columns_list:
            cell = cells.get(column.get("paper_id", ""), {})
            text = str(cell.get("text", "论文未提及"))
            labels = "；".join(citation.get("label", "") for citation in cell.get("citations", []))
            if labels:
                text += "（" + labels + "）"
            row_cells.append(text.replace("|", "\\|").replace("\r\n", "<br>").replace("\n", "<br>").replace("\r", "<br>"))
        lines.append("| {} | {} |".format(row.get("label", dimension), " | ".join(row_cells)))
    if table.get("caveats"):
        lines.append("")
        lines.append("## 口径备注")
        for caveat in table["caveats"]:
            lines.append("- " + caveat.get("text", ""))
    return "\n".join(lines)
