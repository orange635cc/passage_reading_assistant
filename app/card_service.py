"""速读卡生成服务：五栏目固定顺序、出处校验、版本管理。"""

import threading

from core import anchor, columns, naming
from core.evidence import content_paragraphs
from core.retrieval import excerpt, thresholds
from infra import clock
from infra.errors import AppError
from infra.writer import WRITER

from . import config_service, repo, tasks, translate_service

MAX_ITEMS_PER_SECTION = 3
MAX_CARD_ITEMS = 10

# r10 回滚开关：False 时 get_card 不重建翻译条目注册（故障一现象复现）
_REGISTER_ON_READ = True


def _find_valid_card(batch_id, paper_id):
    for card in repo.list_cards(batch_id):
        if card.get("header", {}).get("paper_id") == paper_id and card.get("status") == "valid":
            return card
    return None


def _build_sections(batch, paper_id, context):
    paragraphs = content_paragraphs(context.paragraphs(paper_id))
    assigned = columns.assign_sections(paragraphs)
    sections = []
    for order, column in enumerate(thresholds.COLUMN_ORDER):
        items = []
        for paragraph in assigned.get(column, [])[:MAX_ITEMS_PER_SECTION]:
            quote = excerpt.clip(paragraph.get("text", ""), "", thresholds.MAX_QUOTE_CHARS)
            if not quote:
                continue
            anchor_obj = {
                "paper_id": paper_id,
                "page": paragraph["page"],
                "para": paragraph["para"],
                "quote": quote,
            }
            valid, _rejected = anchor.verify_all([anchor_obj], context)
            if not valid:
                continue
            items.append({"kind": "quote", "text": quote[:300], "citations": valid})
        if not items:
            items = [{"kind": "missing", "text": "未检索到明确依据", "citations": []}]
        sections.append({"name": column, "order": order, "items": items[:MAX_CARD_ITEMS]})
    return sections


def _header(batch, paper_id, detail):
    meta = detail.get("meta") or {}
    return {
        "paper_id": paper_id,
        "title": meta.get("title") or _paper_title(batch, paper_id) or "未识别",
        "authors": meta.get("authors") or [],
        "year": meta.get("year") if meta.get("year") is not None else "未识别",
        "venue": meta.get("venue") or "未识别",
    }


def _paper_title(batch, paper_id):
    for paper in batch.get("papers", []):
        if paper["paper_id"] == paper_id:
            return paper.get("title")
    return None


def _card_slots(card):
    """卡片翻译条目构造（r10 纯函数：生成时注册与读取时重建共用）。

    owner=paper_id、field=栏目名、index=条目序号（4 段文法，DC-1/DC-3）；
    零副作用（不触碰 _REGISTRY、零 IO），遍历顺序与既有口径逐行一致。
    """
    slots = []
    order = 0
    paper_id = (card.get("header") or {}).get("paper_id")
    for section in card.get("sections") or []:
        section_name = section.get("name")
        for index, item in enumerate(section.get("items") or []):
            slots.append(
                translate_service.make_slot(
                    "card",
                    paper_id,
                    section_name,
                    item.get("text", ""),
                    order,
                    index=index,
                )
            )
            order += 1
    return slots


def _plan_card(batch_id, card):
    slots = _card_slots(card)
    if not slots:
        return None
    return translate_service.plan("card", slots, batch_id=batch_id)


def _strip_translation(card):
    card.pop("translation_summary", None)
    card.pop("translation_enabled_at_gen", None)
    for section in card.get("sections", []):
        for item in section.get("items", []):
            item.pop("translation", None)
    return card


def generate_card(batch, paper_id, force_regenerate=False, model_reading=False):
    if model_reading:
        from .model_reading import card
        return card(batch, paper_id, force_regenerate)
    def generate():
        batch_id = batch["batch_id"]
        context = repo.build_context(batch)
        if not context.is_readable(paper_id):
            raise AppError("E_PAPER_NOT_READY", detail="论文不可生成速读卡")
        existing = _find_valid_card(batch_id, paper_id)
        if existing and not force_regenerate:
            return existing
        detail = repo.load_paper(batch_id, paper_id)
        sections = _build_sections(batch, paper_id, context)
        card = {
            "format_version": 1,
            "card_id": naming.card_id(),
            "version": int((existing or {}).get("version", 0)) + 1,
            "status": "valid",
            "mode": "retrieval_classify",
            "paper_version": detail.get("version", 1),
            "header": _header(batch, paper_id, detail),
            "sections": sections,
            "generated_at": clock.now_iso(),
        }
        for old in repo.list_cards(batch_id):
            if old.get("header", {}).get("paper_id") == paper_id and old.get("status") == "valid":
                old["status"] = "superseded"
                repo.save_card(batch_id, old)
        repo.save_card(batch_id, card)
        planned = _plan_card(batch_id, card)
        if planned is not None and translate_service.has_translation(planned.get("summary")):
            card = translate_service.apply_to_card(card, planned)
            repo.save_card(batch_id, card)
        repo.append_record(
            batch_id,
            {
                "type": "card",
                "record_id": naming.record_id(),
                "card_id": card["card_id"],
                "paper_id": paper_id,
                "occurred_at": card["generated_at"],
            },
        )
        return card

    return WRITER.run_sync(generate)


def generate_async(batch, paper_id, force_regenerate=False, model_reading=False):
    task = tasks.create_task("card", paper_id)

    def job():
        try:
            tasks.update_progress(task["task_id"], {"stage": "generating"})
            latest = repo.load_batch(batch["batch_id"])
            card = generate_card(latest, paper_id, force_regenerate, **({"model_reading": True} if model_reading else {}))
            tasks.set_result(
                task["task_id"], "completed", result={"card_id": card["card_id"]}
            )
        except AppError as exc:
            tasks.set_result(task["task_id"], "failed", exc.to_payload())
        except Exception as exc:  # noqa: BLE001
            tasks.set_result(task["task_id"], "failed", {"code": "E_WRITE_FAILED", "message": str(exc)})

    threading.Thread(target=job, name="card-" + paper_id, daemon=True).start()
    return task["task_id"]


def get_card(batch_id, paper_id):
    card = _find_valid_card(batch_id, paper_id)
    if card is None:
        raise AppError("E_NOT_FOUND", detail="该论文尚无有效速读卡")
    if not config_service.translation_gate().get("enabled"):
        return _strip_translation(card)
    # r10：读取时重建翻译条目注册（服务重启后历史卡片仍可请求补译，
    # TR-1/TR-6）。复用生成时同一纯函数 _card_slots（口径等价，DC-3），
    # 单临界区整批写入、同键覆盖幂等、纯本地零外发零落盘（TR-7）。
    if _REGISTER_ON_READ:
        translate_service.register_slots(batch_id, _card_slots(card))
    return card


def export_card(batch_id, paper_id):
    card = get_card(batch_id, paper_id)
    lines = [
        "# 速读卡 · {}".format(card["header"].get("paper_id")),
        "标题：{}".format(card["header"].get("title")),
        "作者：{}".format("、".join(card["header"].get("authors") or []) or "未识别"),
        "年份：{}".format(card["header"].get("year")),
        "出版物：{}".format(card["header"].get("venue")),
        "",
    ]
    labels = {
        "research_question": "研究问题",
        "method": "方法",
        "data": "数据",
        "conclusion": "主要结论",
        "limitation": "局限",
    }
    for section in card.get("sections", []):
        lines.append("## " + labels.get(section["name"], section["name"]))
        for item in section.get("items", []):
            citations = "；".join(citation.get("label", "") for citation in item.get("citations", []))
            lines.append("- {}{}".format(item.get("text", ""), "（{}）".format(citations) if citations else ""))
        lines.append("")
    return "\n".join(lines)
