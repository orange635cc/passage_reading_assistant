"""T161 计时脚本：输出双语开启/关闭两态 p95 与增量。

用法：python -m tests.perf_report
"""

import json
import time

from app import card_service, compare_service, qa_service
from tests import translation_support as support

BATCH_ID = support.BATCH_ID
PAPERS = ["P1", "P2", "P3", "P4", "P5"]
QUESTION = "method accuracy"
REPEATS = 7


def p95(values):
    ordered = sorted(values)
    index = max(0, int(round(0.95 * (len(ordered) - 1))))
    return round(ordered[index], 2)


def measure(action):
    action()
    samples = []
    for _ in range(REPEATS):
        started = time.perf_counter()
        action()
        samples.append((time.perf_counter() - started) * 1000.0)
    return p95(samples)


def collect():
    report = {}
    with support.workspace():
        support.write_service(offline=True, translation_enabled=True)
        batch = support.make_batch(BATCH_ID, support.citation_papers(5, 12))

        card = card_service.generate_card(batch, "P1")
        seeded = 0
        for section in card.get("sections", []):
            for item in section.get("items", []):
                if item.get("kind") == "quote":
                    support.seed_translation(BATCH_ID, item["text"])
                    seeded += 1
        card_service.generate_card(batch, "P1", force_regenerate=True)
        report["card_first_screen_cache_seeded"] = seeded
        report["card_first_screen_ms"] = measure(
            lambda: card_service.get_card(BATCH_ID, "P1")
        )
        support.write_service(translation_enabled=False)
        report["card_first_screen_baseline_ms"] = measure(
            lambda: card_service.get_card(BATCH_ID, "P1")
        )
        support.write_service(translation_enabled=True)

        report["card_generate_ms"] = measure(
            lambda: card_service.generate_card(
                batch, "P1", force_regenerate=True
            )
        )
        support.write_service(translation_enabled=False)
        report["card_generate_baseline_ms"] = measure(
            lambda: card_service.generate_card(
                batch, "P1", force_regenerate=True
            )
        )
        support.write_service(translation_enabled=True)

        report["qa_ms"] = measure(
            lambda: qa_service.ask(batch, QUESTION, mode="retrieval")
        )
        support.write_service(translation_enabled=False)
        report["qa_baseline_ms"] = measure(
            lambda: qa_service.ask(batch, QUESTION, mode="retrieval")
        )
        support.write_service(translation_enabled=True)

        report["table_ms"] = measure(
            lambda: compare_service.generate_table(batch, PAPERS)
        )
        support.write_service(translation_enabled=False)
        report["table_baseline_ms"] = measure(
            lambda: compare_service.generate_table(batch, PAPERS)
        )
    return report


def main():
    report = collect()
    for name, budget in (
        ("card_first_screen", 200),
        ("card_generate", 150),
        ("qa", 200),
        ("table", 250),
    ):
        report[name + "_delta_ms"] = round(
            max(0.0, report[name + "_ms"] - report[name + "_baseline_ms"]), 2
        )
        report[name + "_budget_ms"] = budget
        report[name + "_pass"] = report[name + "_delta_ms"] <= budget
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()