"""双语输出测试基座：临时工作区、合成批次、缓存播种与模型桩。

本模块不是测试用例（文件名不以 test_ 开头），供 T152–T161 复用。
"""

import contextlib
import os
import shutil
import tempfile

from app import repo, translate_service
from core.translation import text as ttext
from infra.store import init_workspace, paths

BATCH_ID = "b_20261119120000_tst1"
ENGINE = "openai-compat/default"
BUILTIN_STAMP = "2026-11-19T12:00:00"


def reset_runtime():
    """清空进程内登记表、在途表与缓存计数。"""
    with translate_service._REGISTRY_LOCK:
        translate_service._REGISTRY.clear()
    with translate_service._INFLIGHT_LOCK:
        translate_service._INFLIGHT.clear()
    repo._TRANSLATION_COUNTERS.update({"hits": 0, "misses": 0, "evicted": 0})


@contextlib.contextmanager
def workspace():
    """临时数据目录；退出时恢复全局 _DATA_DIR 并删除目录。"""
    old = paths._DATA_DIR
    tmp = tempfile.mkdtemp(prefix="pr_tr_ws_")
    try:
        init_workspace(tmp)
        reset_runtime()
        yield tmp
    finally:
        reset_runtime()
        paths._DATA_DIR = old
        shutil.rmtree(tmp, ignore_errors=True)


def config_dir():
    directory = os.path.join(paths.data_dir(), "config")
    os.makedirs(directory, exist_ok=True)
    return directory


def write_service(offline=True, translation_enabled=True, **extra):
    payload = {
        "format_version": 1,
        "offline": bool(offline),
        "mode": "retrieval",
        "log_level": "INFO",
        "translation_enabled": bool(translation_enabled),
    }
    payload.update(extra)
    repo.write_json_abs(os.path.join(config_dir(), "service.json"), payload)
    return payload


def write_model(address=None, credential=None, model="test-model", last_test_ok=None):
    payload = {"format_version": 1, "model": model}
    if address:
        payload["address"] = address
    if credential:
        payload["credential"] = credential
    if last_test_ok is not None:
        payload["last_test"] = {
            "ok": bool(last_test_ok),
            "at": BUILTIN_STAMP,
            "message": "stub",
        }
    repo.write_json_abs(os.path.join(config_dir(), "model.json"), payload)
    return payload


def make_batch(bid, papers, topic="双语测试批次"):
    """写入合成批次：papers 为 [{paper_id,title,paragraphs,page_count}]。"""
    base = paths.batch_dir(bid)
    for sub in ("papers", "cards", "tables", "records"):
        os.makedirs(os.path.join(base, sub), exist_ok=True)
    batch = {
        "batch_id": bid,
        "topic": topic,
        "status": "ready",
        "created_at": BUILTIN_STAMP,
        "format_version": 1,
        "papers": [],
    }
    for spec in papers:
        pid = spec["paper_id"]
        paragraphs = spec.get("paragraphs") or []
        pages = int(
            spec.get("page_count")
            or max([int(item.get("page", 1)) for item in paragraphs] or [1])
        )
        batch["papers"].append(
            {
                "paper_id": pid,
                "title": spec.get("title") or pid,
                "status": "readable",
                "version": int(spec.get("version", 1)),
                "sha256": "0" * 64,
                "file_name": pid + ".pdf",
                "file_size": 1024,
                "page_count": pages,
                "pages": pages,
                "ingested_at": BUILTIN_STAMP,
                "failure": None,
            }
        )
        repo.save_paragraphs(bid, pid, paragraphs, pages)
        repo.save_paper(
            bid,
            pid,
            {
                "format_version": 1,
                "paper_id": pid,
                "status": "readable",
                "version": int(spec.get("version", 1)),
                "sha256": "0" * 64,
                "file_name": pid + ".pdf",
                "file_size": 1024,
                "page_count": pages,
                "has_text_layer": True,
                "ingested_at": BUILTIN_STAMP,
                "failure": None,
                "meta": {
                    "title": spec.get("title") or pid,
                    "authors": ["Tester"],
                    "year": 2026,
                    "venue": "Local",
                },
            },
        )
    repo.save_batch(batch)
    return batch


def paragraph(text, page=1, para=1, lang="en"):
    return {"page": int(page), "para": int(para), "text": text, "lang": lang}


def english_paragraphs(count, keyword="method", page_chars=6, start_page=1):
    """生成 count 段含关键词的英文段落，每页 page_chars 段。"""
    output = []
    for index in range(count):
        page = start_page + index // max(1, page_chars)
        para = index % max(1, page_chars) + 1
        text = (
            "Paragraph {num} describes the {kw} with 12 layers and 92.5% accuracy "
            "on the benchmark dataset; the conclusion shows a stable result."
        ).format(num=index + 1, kw=keyword)
        output.append(paragraph(text, page=page, para=para))
    return output


def chinese_text(size=6):
    base = "该方法在数据集上取得了稳定的准确率并给出结论"
    return (base * ((size // len(base)) + 1))[:size]


def translated_text(source, size=40):
    """构造可通过内容校验的译文：保留数字，长度比例合规。"""
    numbers = ttext.numeric_tokens(source)
    tail = "该段描述了研究方法与实验数据，并给出稳定的结论。"
    head = "译文"
    if numbers:
        head = "译文保留 " + "、".join(numbers) + "，"
    value = head + tail * 3
    while len(value) < size:
        value += tail
    return value[: max(size, 12)]


def seed_translation(
    bid,
    source,
    text=None,
    engine=ENGINE,
    status="ok",
    stamp=BUILTIN_STAMP,
):
    """向分片缓存写入一条条目并刷新索引。"""
    value = ttext.text_hash(source)
    bucket = ttext.bucket_of(value)
    shard = repo.load_translation_shard(bid, bucket)
    body = translated_text(source) if text is None else text
    shard.setdefault("entries", {})[value] = {
        "text_hash": value,
        "src_lang": "en",
        "dst_lang": "zh",
        "text": body,
        "status": status,
        "engine": engine,
        "chars": len(body),
        "translated_at": stamp,
        "last_used_at": stamp,
    }
    repo.save_translation_shard(bid, bucket, shard)
    return value


def seed_many(bid, sources, engine=ENGINE, stamp=BUILTIN_STAMP):
    return [seed_translation(bid, source, engine=engine, stamp=stamp) for source in sources]

CITATION_QUERIES = (
    "method",
    "dataset",
    "metric",
    "conclusion",
    "limitation",
    "contribution",
    "novelty",
    "advantage",
    "benchmark",
    "stable",
    "accuracy",
    "layers",
)


def citation_paragraphs(count=16):
    output = []
    for index in range(count):
        if index % 2 == 0:
            text = (
                "Paragraph {num} studies the method with 12 layers and 92.5% accuracy "
                "on the benchmark dataset; the conclusion is stable."
            ).format(num=index + 1)
        else:
            text = (
                "Paragraph {num} discusses the limitation and reports a novel "
                "contribution with a clear advantage in practice."
            ).format(num=index + 1)
        output.append(paragraph(text, page=1 + index // 8, para=index % 8 + 1))
    return output


def citation_papers(paper_count=5, paragraphs_per_paper=16):
    return [
        {
            "paper_id": "P{}".format(index + 1),
            "title": "Paper {}".format(index + 1),
            "paragraphs": citation_paragraphs(paragraphs_per_paper),
            "page_count": 2,
        }
        for index in range(paper_count)
    ]


def collect_citations(batch, queries=CITATION_QUERIES):
    """按多个问题累计引用样本（每题最多 5-6 条）。"""
    from app import qa_service

    citations = []
    results = []
    for query in queries:
        result = qa_service.ask(batch, query)
        results.append(result)
        citations.extend(result["citations"])
    return citations, results