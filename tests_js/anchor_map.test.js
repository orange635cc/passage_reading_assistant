import test from "node:test";
import assert from "node:assert/strict";

test("截到行末断词的引用仍能定位到完整单词开头", () => {
  const range = findQuoteRange("This paper considers this task as a planning problem", "This paper considers this task as a plan-");
  assert.ok(range);
  assert.equal(range.start, 0);
});

import {
  normalizeForMatch,
  findQuoteRange,
  buildTextMap,
  rangeToItemIndexes,
} from "../static/js/anchor_map.js";

test("PDF ligatures and end-of-line hyphenation preserve highlight mapping", () => {
  const map = buildTextMap([{str: "Efﬁcient empha-", hasEOL: true}, {str: "sizes layouts."}]);
  const range = findQuoteRange(map.text, "Efficient emphasizes layouts.");
  assert.ok(range);
  assert.deepEqual(rangeToItemIndexes(map, range), [0, 1]);
});

test("normalizeForMatch 合并空白并去首尾", () => {
  assert.equal(normalizeForMatch("  a \n b\t c  "), "a b c");
});

test("findQuoteRange 单 item 命中", () => {
  // 区间坐标基于去空白归一化文本（与 buildTextMap().text 同坐标系）。
  const range = findQuoteRange("The quick brown fox", "quick brown");
  assert.deepEqual(range, { start: 3, end: 13 });
});

test("findQuoteRange 跨 item 去空白命中", () => {
  const range = findQuoteRange("Hello World", "HelloWorld");
  assert.deepEqual(range, { start: 0, end: 10 });
});

test("findQuoteRange 多空白仍命中", () => {
  const range = findQuoteRange("a   b\n\tc", "b c");
  assert.deepEqual(range, { start: 1, end: 3 });
});

test("findQuoteRange 多处命中取首个", () => {
  const range = findQuoteRange("xy xy xy", "xy");
  assert.deepEqual(range, { start: 0, end: 2 });
});

test("findQuoteRange 未命中返回 null", () => {
  assert.equal(findQuoteRange("abc", "xyz"), null);
});

test("findQuoteRange 空摘录返回 null 且不跨页", () => {
  assert.equal(findQuoteRange("abc", ""), null);
  assert.equal(findQuoteRange("page-one", "page-two"), null);
});

test("buildTextMap 记录字符区间到 item 映射", () => {
  const map = buildTextMap([{ str: "Hello " }, { str: "World" }]);
  assert.equal(map.text, "HelloWorld");
  assert.deepEqual(map.entries[0], { itemIndex: 0, start: 0, end: 5 });
  assert.deepEqual(map.entries[1], { itemIndex: 1, start: 5, end: 10 });
});

test("rangeToItemIndexes 命中跨 item 区间", () => {
  const map = buildTextMap([{ str: "Hello " }, { str: "World" }]);
  const indexes = rangeToItemIndexes(map, { start: 3, end: 7 });
  assert.deepEqual(indexes, [0, 1]);
});
