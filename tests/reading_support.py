"""Deterministic model transport for HTTP lifecycle tests (no external requests)."""
import functools
import json
import re
from unittest.mock import patch

from core.retrieval.thresholds import COLUMN_ORDER


def response(cfg, prompt):
    sources = re.findall(r"\[(S\d+)\|(P\d+)\|第\d+页\|段\d+\] ([^\n]+)", prompt)
    by_paper = {}
    for sid, pid, text in sources:
        if pid not in by_paper:
            by_paper[pid] = {"text": "模型生成的中文解释，说明论文的研究内容和方法。", "evidence": [{"id": sid, "quote": text[:90]}]}
    first = next(iter(by_paper.values()))
    if '"sections"' in prompt or '\\"sections\\"' in prompt:
        value = {"sections": [{"name": name, "items": [first]} for name in COLUMN_ORDER]}
    elif '"cells"' in prompt:
        value = {"cells": {d: by_paper for d in ("method", "dataset", "metric", "conclusion")}, "summary": [first]}
    else:
        value = {"answer": [first]}
    return json.dumps(value, ensure_ascii=False)


def with_reading_model(fn):
    @functools.wraps(fn)
    def run(*args, **kwargs):
        with patch("app.model_reading.configuration", return_value={"address": "https://example.test", "offline": False}), \
             patch("infra.llm_client.read_papers", side_effect=response):
            return fn(*args, **kwargs)
    return run
