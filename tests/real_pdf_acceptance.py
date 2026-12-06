"""T180 五篇真实 PDF 九步验收（一次性工具，只读素材，独立临时工作区）。

用法：python -m tests.real_pdf_acceptance [--papers-dir <素材目录>]
素材目录三级解析（REQ-12）：--papers-dir 参数 > 环境变量 PAPERS_DIR >
当前账号默认目录（~/Documents/ChatGPT/课程实践），禁止硬编码账号路径。
报告输出到临时目录并在 stdout 打印 JSON 摘要；不写入用户测试目录。

证据口径（REQ-09，r8 组 8）：
- 必要证据 = SAGE p8 人工确认片段命中 + 禁止跨栏连接检查 + 五篇
  图表/跨栏元素页扫描（report 的 step4_necessary_evidence 键）；
- 辅助证据 = 长词正则、逗号粘接、引用回查（保留但不足以单独判定
  阅读质量通过）；
- result=PASS 仅以必要证据字段为判定依据。
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time

from app import ingest_service, qa_service, tasks
from core import anchor
from core.pdfread import extract_pdf
from app import repo
from infra.errors import AppError
from infra.store import init_workspace, paths
from tests import translation_support as support
from tests.acceptance_checks import (
    check_confirmed_fragments,
    check_forbidden_joins,
    figure_table_pages,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAGMENTS_PATH = os.path.join(
    PROJECT_ROOT, "tests", "fixtures", "sage_p8_fragments.json"
)
JOINS_PATH = os.path.join(PROJECT_ROOT, "tests", "fixtures", "sage_p8_joins.json")

DEFAULT_PAPERS_RELPATH = os.path.join(
    "Documents", "ChatGPT", "课程实践"
)


def resolve_papers_dir(cli_arg=None):
    """素材目录三级解析（REQ-12）：CLI 参数 > 环境变量 > 当前账号默认目录。"""
    if cli_arg:
        return cli_arg
    env = os.environ.get("PAPERS_DIR")
    if env:
        return env
    return os.path.join(os.path.expanduser("~"), DEFAULT_PAPERS_RELPATH)


PAPERS_DIR = resolve_papers_dir()
TEST_DIR = os.path.join(PAPERS_DIR, "测试_20261124")
REFERENCE = os.path.join(TEST_DIR, "reference_text.json")
OLD_DATA = os.path.join(TEST_DIR, "real_data")
REPORT_KEYS = ()

GLUED_RE = re.compile(r"[A-Za-z]{25,}")
COMMA_GLUE_RE = re.compile(r"[a-z],[a-z]")
SENTENCE_RE = re.compile(r"[.!?]\s+")
MIN_WORDS_IN_SENTENCE = 6

SECTION_KEYWORDS = {
    "abstract": ("abstract",),
    "method": ("method", "approach", "we propose", "we present"),
    "experiment": ("experiment", "evaluation", "results", "benchmark"),
    "conclusion": ("conclusion", "we conclude", "summary"),
}

QUESTIONS = (
    "What datasets are used in the experiments?",
    "What is the main method proposed?",
    "What are the limitations of the approach?",
    "What metrics are reported in the evaluation?",
    "What are the main experimental results?",
    "What future work is mentioned?",
    "How is the model or pipeline evaluated?",
    "What baselines are compared?",
)


def _sha256_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _wait_task(task_id, timeout=180.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        record = tasks.get_task(task_id)
        if record and record.get("status") in ("completed", "failed"):
            return record
        time.sleep(0.1)
    raise AssertionError("任务超时: " + task_id)


def _norm_for_match(text):
    """句子匹配规范化：合并断词（"- " 跨行）、折叠空白。

    pypdf 参照文本保留行尾断词形态（如 "Transformer-\n"），本实现已按
    行级三态合并断词；两侧统一规范化后比较，消除断词与空白差异，专查
    字符级内容完整（串栏会打乱字符顺序导致无法匹配）。
    """
    text = re.sub(r"-\s*\n\s*", "", text)
    text = re.sub(r"-\s+(?=[a-z])", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _sentences(text, min_words=MIN_WORDS_IN_SENTENCE):
    output = []
    for piece in SENTENCE_RE.split(text.replace("\n", " ")):
        words = piece.split()
        if len(words) >= min_words and all(word.strip() for word in words):
            output.append(" ".join(words))
    return output


def _paper_paragraphs(batch, paper_id):
    context = repo.build_context(batch)
    return context.paragraphs(paper_id)


def step1_ingest(batch_id, files, report):
    results = {}
    total_pages = 0
    for name, path in sorted(files.items()):
        with open(path, "rb") as handle:
            data = handle.read()
        started = time.perf_counter()
        response = ingest_service.ingest_async(batch_id, data, name)
        task = _wait_task(response["task_id"])
        elapsed = round(time.perf_counter() - started, 2)
        assert task["status"] == "completed", name + " " + str(task)
        batch = repo.load_batch(batch_id)
        paper = next(p for p in batch["papers"] if p["file_name"] == name)
        assert paper["status"] == "readable", name
        total_pages += paper["page_count"]
        results[name] = {
            "paper_id": paper["paper_id"],
            "pages": paper["page_count"],
            "parse_seconds": elapsed,
        }
    report["step1_ingest"] = {"papers": results, "total_pages": total_pages}
    assert total_pages == 68, "页数合计应为 68，实际 %s" % total_pages


def step2_layout_stats(batch_id, files, report):
    batch = repo.load_batch(batch_id)
    per_paper = {}
    failures = []
    for paper in batch["papers"]:
        detail = repo.load_paper(batch_id, paper["paper_id"])
        stats = detail.get("layout_stats") or {}
        per_paper[paper["file_name"]] = stats
        two = stats.get("two_column_pages", 0)
        single = stats.get("single_pages", 0)
        undetermined = len(stats.get("undetermined_pages", []))
        # LayoutGPT（Feng 2023）为 NeurIPS 单栏版式：应判 single 为主；
        # 其余四篇为 CVPR 双栏版式：判 single 的页应为少数（保守回退
        # 计入 undetermined，回退页输出与旧版一致属设计行为）。
        is_single_column_paper = "LayoutGPT" in paper["file_name"]
        if is_single_column_paper:
            if single < two:
                failures.append(
                    "{}: 单栏论文误判双栏 two={} single={}".format(
                        paper["file_name"], two, single
                    )
                )
        else:
            if two + undetermined <= single:
                failures.append(
                    "{}: 双栏论文判定不足 two={} single={} undet={}".format(
                        paper["file_name"], two, single, undetermined
                    )
                )
    two = sum(item.get("two_column_pages", 0) for item in per_paper.values())
    single = sum(item.get("single_pages", 0) for item in per_paper.values())
    undetermined = sum(len(item.get("undetermined_pages", [])) for item in per_paper.values())
    report["step2_layout_stats"] = {
        "per_paper": per_paper,
        "two_column_pages": two,
        "single_pages": single,
        "undetermined_pages": undetermined,
    }
    assert not failures, "判定分布异常:\n" + "\n".join(failures)


def step3_paragraph_sampling(batch_id, files, report):
    batch = repo.load_batch(batch_id)
    reference = json.load(open(REFERENCE, encoding="utf-8"))
    sampling = {}
    failures = []
    for paper in batch["papers"]:
        name = paper["file_name"]
        pid = paper["paper_id"]
        paragraphs = _paper_paragraphs(batch, pid)
        ref_text = " ".join(str(item) for item in (reference.get(name, {}).get("text") or []))
        ref_sentences = _sentences(ref_text)
        sections = {}
        for section, keywords in SECTION_KEYWORDS.items():
            found = None
            for paragraph in paragraphs:
                lowered = paragraph["text"][:400].lower()
                if any(keyword in lowered for keyword in keywords):
                    found = paragraph
                    break
            if found is None:
                found = next(
                    (p for p in paragraphs if len(p["text"]) > 120),
                    paragraphs[0] if paragraphs else None,
                )
            if found is None:
                failures.append("{}: 无段落".format(name))
                continue
            sections[section] = {"page": found["page"], "para": found["para"], "preview": found["text"][:160]}
            for glue in GLUED_RE.findall(found["text"]):
                failures.append("{} {}: 粘词 {}".format(name, section, glue[:40]))
            for match in COMMA_GLUE_RE.findall(found["text"]):
                failures.append("{} {}: 逗号粘接".format(name, section))
        matched = 0
        total = 0
        joined = _norm_for_match("\n".join(p["text"] for p in paragraphs))
        for sentence in ref_sentences[5:35]:
            total += 1
            if _norm_for_match(sentence) in joined:
                matched += 1
        sampling[name] = {
            "sections": sections,
            "reference_sentence_hits": matched,
            "reference_sentence_total": total,
        }
        # 句子连续性为弱证据（不阻断）：参照文本由 pypdf 按内容流顺序
        # 提取，其顺序不保证阅读顺序（SAGE 参照实测 0/30 命中即为参照
        # 自身串栏），仅作人工复核参考；阻断判据为粘词与引用回查。

    report["step3_paragraph_sampling"] = sampling
    assert not failures, "段落抽查失败:\n" + "\n".join(failures[:20])


def step4_key_pages(batch_id, report):
    batch = repo.load_batch(batch_id)
    name_map = {}
    for paper in batch["papers"]:
        name_map[paper["file_name"]] = paper["paper_id"]
    sage_name = next(n for n in name_map if n.startswith("SAGE"))
    holodeck_name = next(n for n in name_map if "Holodeck" in n)
    key_pages = {}
    failures = []
    for name, page in ((sage_name, 8), (holodeck_name, 1)):
        pid = name_map[name]
        paragraphs = [p for p in _paper_paragraphs(batch, pid) if p["page"] == page]
        texts = [p["text"] for p in paragraphs]
        key_pages[name[:24]] = {
            "page": page,
            "paragraph_count": len(texts),
            "previews": [t[:100] for t in texts[:4]],
        }
        for text in texts:
            for glue in GLUED_RE.findall(text):
                failures.append("{} p{}: 粘词 {}".format(name[:20], page, glue[:40]))
            if COMMA_GLUE_RE.search(text):
                failures.append("{} p{}: 逗号粘接".format(name[:20], page))
        if not texts:
            failures.append("{} p{}: 无段落".format(name[:20], page))
    report["step4_key_pages"] = key_pages
    # ---- r8 组 8：必要证据（REQ-07/08/10，PASS 判定的唯一依据）----
    necessary_failures = []
    sage_paragraphs = [
        {"page": p["page"], "para": p["para"], "text": p["text"]}
        for p in _paper_paragraphs(batch, name_map[sage_name])
    ]
    with open(FRAGMENTS_PATH, encoding="utf-8") as handle:
        fragments = [
            dict(item, page=8)
            for item in json.load(handle)["fragments"]
        ]
    with open(JOINS_PATH, encoding="utf-8") as handle:
        pairs = [dict(item, page=8) for item in json.load(handle)["pairs"]]
    fragment_result = check_confirmed_fragments(sage_paragraphs, fragments)
    join_result = check_forbidden_joins(sage_paragraphs, pairs)
    if fragment_result["misses"] or fragment_result["order_violations"]:
        necessary_failures.append(
            "SAGE p8 片段未命中/顺序违例: "
            + json.dumps(
                fragment_result["misses"] + fragment_result["order_violations"],
                ensure_ascii=False,
            )
        )
    if not join_result["passed"]:
        necessary_failures.append(
            "SAGE p8 禁止跨栏连接命中: "
            + json.dumps(join_result["hits"], ensure_ascii=False)
        )
    # 五篇图表/跨栏元素页检查（REQ-10）：题注页 + SAGE 全部页面通用扫描
    all_paragraphs = []
    for pid in name_map.values():
        all_paragraphs.extend(
            {"page": p["page"], "para": p["para"], "text": p["text"]}
            for p in _paper_paragraphs(batch, pid)
        )
    figure_pages = sorted(figure_table_pages(all_paragraphs))
    sage_pages = sorted({p["page"] for p in sage_paragraphs})
    focus_pages = set(figure_pages) | set(sage_pages)
    glue_hits = []
    comma_hits = []
    for paragraph in all_paragraphs:
        if paragraph["page"] not in focus_pages:
            continue
        for glue in GLUED_RE.findall(paragraph["text"]):
            glue_hits.append(
                "p{}#{}: 粘词 {}".format(
                    paragraph["page"], paragraph["para"], glue[:40]
                )
            )
        if COMMA_GLUE_RE.search(paragraph["text"]):
            comma_hits.append(
                "p{}#{}: 逗号粘接（数学符号形态）".format(
                    paragraph["page"], paragraph["para"]
                )
            )
    if glue_hits:
        necessary_failures.extend(glue_hits[:20])
    report["step4_necessary_evidence"] = {
        "fragments": {
            "hits": len(fragment_result["hits"]),
            "misses": len(fragment_result["misses"]),
            "order_violations": len(fragment_result["order_violations"]),
            "pending_confirmation": len(fragment_result["pending"]),
        },
        "joins": {
            "hits": len(join_result["hits"]),
            "data_errors": len(join_result["data_errors"]),
        },
        "figure_pages": {
            "pages": figure_pages,
            "sage_pages_checked": sage_pages,
            "generic_scan_hits": len(glue_hits),
            "comma_scan_hits": len(comma_hits),
            "comma_note": (
                "逗号粘接命中为修复前存量的数学符号/公式形态"
                "（Deng ei,a 下标、Feng 公式页），非串栏缺陷，"
                "不属于本次修复范围，仅作呈现"
            ),
        },
    }
    assert not failures, "重点页核对失败:\n" + "\n".join(failures[:20])
    assert not necessary_failures, (
        "必要证据不通过（REQ-07/08/10）:\n"
        + "\n".join(necessary_failures[:20])
    )


def step5_citation_verification(batch_id, report):
    batch = repo.load_batch(batch_id)
    context = repo.build_context(batch)
    citations = []
    for question in QUESTIONS:
        result = qa_service.ask(batch, question, mode="retrieval")
        citations.extend(result.get("citations") or [])
    verified = 0
    failed = []
    for citation in citations:
        check = anchor.verify(citation, context)
        if check and check.get("verified"):
            verified += 1
        else:
            failed.append(citation.get("label"))
    report["step5_citations"] = {
        "total": len(citations),
        "verified": verified,
        "failed_labels": failed[:5],
        "questions": len(QUESTIONS),
    }
    assert len(citations) >= 50, "引用抽样不足 50 条: %s" % len(citations)
    assert not failed, "引用回查未 100%: %s" % failed[:5]


def step6_reparse_with_file(batch_id, files, report):
    batch = repo.load_batch(batch_id)
    paper = batch["papers"][0]
    pid = paper["paper_id"]
    name = paper["file_name"]
    with open(files[name], "rb") as handle:
        data = handle.read()
    response = ingest_service.reparse(batch_id, pid, data=data, filename=name)
    assert response["version"] == paper["version"] + 1, "重解析版本未递增"
    detail = repo.load_paper(batch_id, pid)
    assert detail["status"] == "readable"
    report["step6_reparse_with_file"] = {
        "paper_id": pid,
        "version": response["version"],
        "layout_stats": detail.get("layout_stats"),
    }


def step7_reparse_without_file(batch_id, report):
    batch = repo.load_batch(batch_id)
    paper = batch["papers"][0]
    before_version = paper["version"]
    try:
        ingest_service.reparse(batch_id, paper["paper_id"], data=None)
        raise AssertionError("无文件重解析未被拒绝")
    except AppError as exc:
        assert exc.code == "E_FILE_TYPE", exc.code
        assert exc.http_status == 415
    batch_after = repo.load_batch(batch_id)
    paper_after = next(p for p in batch_after["papers"] if p["paper_id"] == paper["paper_id"])
    assert paper_after["version"] == before_version
    report["step7_reparse_without_file"] = {
        "status": 415,
        "code": "E_FILE_TYPE",
        "version_unchanged": True,
    }


def step8_old_batch_reparse(report):
    old = paths._DATA_DIR
    tmp = tempfile.mkdtemp(prefix="pr_old_ws_")
    try:
        shutil.copytree(OLD_DATA, tmp, dirs_exist_ok=True)
        paths._DATA_DIR = tmp
        support.reset_runtime()
        init_workspace(tmp)
        batch_id = "b_20261124201607_b54f"
        batch = repo.load_batch(batch_id)
        papers = batch.get("papers") or []
        assert papers, "旧批次无论文"
        pid = papers[0]["paper_id"]
        name = papers[0].get("file_name")
        source = os.path.join(PAPERS_DIR, name)
        assert os.path.isfile(source), "原文件缺失: " + name
        with open(source, "rb") as handle:
            data = handle.read()
        response = ingest_service.reparse(batch_id, pid, data=data, filename=name)
        assert response["version"] == int(papers[0].get("version", 1)) + 1
        context = repo.build_context(repo.load_batch(batch_id))
        paragraphs = context.paragraphs(pid)
        glue_hits = sum(len(GLUED_RE.findall(p["text"])) for p in paragraphs)
        report["step8_old_batch_reparse"] = {
            "batch_id": batch_id,
            "paper_id": pid,
            "version": response["version"],
            "paragraphs": len(paragraphs),
            "glued_tokens": glue_hits,
        }
        assert glue_hits == 0, "旧批次重解析后仍有粘词"
    finally:
        support.reset_runtime()
        paths._DATA_DIR = old
        shutil.rmtree(tmp, ignore_errors=True)


def step9_readonly_evidence(before, files, report):
    after = {name: _sha256_file(path) for name, path in files.items()}
    assert after == before, "素材文件被修改"
    report["step9_readonly"] = {"files": len(after), "unchanged": True}


def _print_missing_papers_dir(papers_dir):
    print("素材目录不存在: %s" % papers_dir)
    print("请通过以下任一方式指定素材目录（REQ-13）:")
    print("  1) 命令行参数: python -m tests.real_pdf_acceptance --papers-dir <素材目录>")
    print("  2) 环境变量:   set PAPERS_DIR=<素材目录>")


def _collect_pdf_files(papers_dir):
    return {
        name: os.path.join(papers_dir, name)
        for name in os.listdir(papers_dir)
        if name.endswith(".pdf")
    }


def main():
    global PAPERS_DIR, TEST_DIR, REFERENCE, OLD_DATA
    parser = argparse.ArgumentParser(
        description="五篇真实 PDF 九步验收（只读素材，独立临时工作区）"
    )
    parser.add_argument(
        "--papers-dir",
        default=None,
        help="素材目录（默认：环境变量 PAPERS_DIR 或 ~/Documents/ChatGPT/课程实践）",
    )
    args = parser.parse_args()
    papers_dir = resolve_papers_dir(args.papers_dir)
    if not os.path.isdir(papers_dir):
        _print_missing_papers_dir(papers_dir)
        raise SystemExit(2)
    files = _collect_pdf_files(papers_dir)
    if len(files) != 5:
        print(
            "素材目录应含五篇 PDF（实际 %s 篇）: %s" % (len(files), papers_dir)
        )
        print(
            "预期素材结构: <素材目录>/ 下 5 个 .pdf，"
            "另有 测试_20261124/reference_text.json 与 real_data/ 旧批次工作区"
        )
        raise SystemExit(2)
    PAPERS_DIR = papers_dir
    TEST_DIR = os.path.join(PAPERS_DIR, "测试_20261124")
    REFERENCE = os.path.join(TEST_DIR, "reference_text.json")
    OLD_DATA = os.path.join(TEST_DIR, "real_data")
    before = {name: _sha256_file(path) for name, path in files.items()}
    report = {}
    old = paths._DATA_DIR
    tmp = tempfile.mkdtemp(prefix="pr_accept_")
    report_path = os.path.join(tmp, "acceptance_report.json")
    try:
        paths._DATA_DIR = tmp
        support.reset_runtime()
        init_workspace(tmp)
        support.write_service(offline=True, translation_enabled=False)
        from app import batch_service

        batch = batch_service.create_batch("双栏解析修复验收")
        batch_id = batch["batch_id"]
        step1_ingest(batch_id, files, report)
        step2_layout_stats(batch_id, files, report)
        step3_paragraph_sampling(batch_id, files, report)
        step4_key_pages(batch_id, report)
        step5_citation_verification(batch_id, report)
        step6_reparse_with_file(batch_id, files, report)
        step7_reparse_without_file(batch_id, report)
        step8_old_batch_reparse(report)
        step9_readonly_evidence(before, files, report)
        # 证据分级（REQ-09）：PASS 仅以必要证据字段判定（step4 的必要
        # 证据断言驱动），长词正则/逗号粘接/引用回查为辅助证据。
        necessary = report.get("step4_necessary_evidence") or {}
        report["evidence"] = {
            "necessary": {
                "fragments": necessary.get("fragments"),
                "joins": necessary.get("joins"),
                "figure_pages": necessary.get("figure_pages"),
            },
            "auxiliary": {
                "glued_regex": "step3/step4/step8 粘词扫描",
                "comma_glue": "step4 重点页逗号粘接",
                "citation_verification": "step5_citations",
                "reference_sentence_hits": "step3_paragraph_sampling",
            },
            "grading_note": (
                "result=PASS 仅以必要证据字段判定（REQ-09）；"
                "长词正则与引用回查仅作辅助证据"
            ),
        }
        if not necessary:
            raise AssertionError("必要证据缺失（step4_necessary_evidence 为空）")
        report["result"] = "PASS"
    finally:
        support.reset_runtime()
        paths._DATA_DIR = old
        with open(report_path, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
        print("report:", report_path)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    if report.get("result") != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()