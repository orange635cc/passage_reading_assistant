import test from "node:test";
import assert from "node:assert/strict";

import {
  normalizeSelection,
  truncateAtSentence,
  buildSelectionQuote,
  mergeQuotes,
  MAX_QUOTE_CHARS,
  MAX_QUOTES,
  MAX_TOTAL_CHARS,
} from "../static/js/selection_quote.js";

test("normalizeSelection 合并空白去首尾", () => {
  assert.equal(normalizeSelection("  a \n b  "), "a b");
});

test("truncateAtSentence 不超限原样返回", () => {
  assert.equal(truncateAtSentence("short"), "short");
});

test("truncateAtSentence 超限按句界截断", () => {
  // 句号落在 [limit-40, limit] 窗口内才按句界截断。
  const text = "x".repeat(190) + "。" + "y".repeat(60);
  const out = truncateAtSentence(text);
  assert.ok(out.length <= MAX_QUOTE_CHARS);
  assert.ok(out.endsWith("。"));
});

test("truncateAtSentence 无句界硬截 200", () => {
  const text = "x".repeat(300);
  const out = truncateAtSentence(text);
  assert.equal(out.length, MAX_QUOTE_CHARS);
});

test("buildSelectionQuote 正常构造且无敏感字段", () => {
  const quote = buildSelectionQuote({
    paperId: "P1",
    page: 3,
    para: 2,
    text: "some selected sentence.",
    label: "P1 · 第 3 页 · 第 2 段",
  });
  assert.equal(quote.paper_id, "P1");
  assert.equal(quote.page, 3);
  assert.equal(quote.para, 2);
  assert.equal(quote.source, "selection");
  assert.deepEqual(Object.keys(quote).sort(), [
    "label",
    "page",
    "paper_id",
    "para",
    "quote",
    "source",
  ]);
});

test("buildSelectionQuote 缺失/非法入参返回 null", () => {
  assert.equal(buildSelectionQuote({ paperId: "", page: 1, text: "x" }), null);
  assert.equal(buildSelectionQuote({ paperId: "P1", page: 0, text: "x" }), null);
  assert.equal(buildSelectionQuote({ paperId: "P1", page: 1.5, text: "x" }), null);
  assert.equal(buildSelectionQuote({ paperId: "P1", page: 1, text: "  " }), null);
});

test("buildSelectionQuote para 缺失时为 null", () => {
  const quote = buildSelectionQuote({ paperId: "P1", page: 1, text: "abc" });
  assert.equal(quote.para, null);
});

test("mergeQuotes 正常追加", () => {
  const first = { quote: "a" };
  const result = mergeQuotes([first], { quote: "b" });
  assert.equal(result.ok, true);
  assert.equal(result.quotes.length, 2);
});

test("mergeQuotes 拒绝空/超长/超条数/超总量", () => {
  assert.equal(mergeQuotes([], { quote: "" }).ok, false);
  assert.equal(mergeQuotes([], { quote: "x".repeat(201) }).ok, false);
  const three = [{ quote: "a" }, { quote: "b" }, { quote: "c" }];
  assert.equal(three.length, MAX_QUOTES);
  assert.equal(mergeQuotes(three, { quote: "d" }).ok, false);
  // 单条 ≤200、最多 3 条时上限为 600 < 800；用历史超长条目触发累计上限。
  const big = [{ quote: "x".repeat(400) }, { quote: "y".repeat(400) }];
  const result = mergeQuotes(big, { quote: "w" });
  assert.equal(result.ok, false);
  assert.equal(result.reason, "total_too_long");
});