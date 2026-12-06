// r13 L1：动态推荐派生断言（node --test，零依赖零构建）
import { test } from "node:test";
import assert from "node:assert/strict";

const G = await import("../static/js/agent_suggest.js");

const paper = (id, status = "readable") => ({ paper_id: id, status });

function input(overrides = {}) {
  return Object.assign(
    {
      papers: [paper("P1")],
      tab: "papers",
      scope: { mode: "manual", ids: ["P1"] },
      cursor: 0,
      exclude: [],
      recentMessages: [],
    },
    overrides
  );
}

test("可读为空时仅通用起手式且不超过 3 条", () => {
  const items = G.deriveSuggestions(input({ papers: [], scope: { mode: "passive", ids: null } }));
  assert.ok(items.length <= 3);
  assert.ok(items.length > 0);
  for (const item of items) {
    assert.equal(item.kind, "generic");
    assert.equal(item.paperIds, null);
  }
});

test("单篇 + card 命中速读类", () => {
  const items = G.deriveSuggestions(input({ papers: [paper("P1")], tab: "card", scope: { mode: "manual", ids: ["P1"] } }));
  assert.ok(items.some((item) => item.kind === "speed_read"));
});

test("2–5 篇 + compare 命中比较类", () => {
  const items = G.deriveSuggestions(
    input({ papers: [paper("P1"), paper("P2")], tab: "compare", scope: { mode: "manual", ids: ["P1", "P2"] } })
  );
  assert.ok(items.some((item) => item.kind === "compare"));
});

test("单篇 + qa 命中问答类", () => {
  const items = G.deriveSuggestions(input({ papers: [paper("P1")], tab: "qa", scope: { mode: "manual", ids: ["P1"] } }));
  assert.ok(items.some((item) => item.kind === "qa"));
});

test("无范围且无可读时出现不依赖论文的通用项", () => {
  const items = G.deriveSuggestions(input({ papers: [], tab: "papers", scope: { mode: "passive", ids: null } }));
  assert.ok(items.some((item) => item.paperIds === null));
});

test("输出长度 ≤3 且 id/text 不重复", () => {
  const items = G.deriveSuggestions(
    input({
      papers: [paper("P1"), paper("P2"), paper("P3")],
      tab: "qa",
      scope: { mode: "manual", ids: ["P1", "P2", "P3"] },
    })
  );
  assert.ok(items.length <= 3);
  const ids = new Set(items.map((item) => item.id));
  const texts = new Set(items.map((item) => item.text));
  assert.equal(ids.size, items.length);
  assert.equal(texts.size, items.length);
});

test("范围指向不可读论文时不生成需论文项", () => {
  const items = G.deriveSuggestions(
    input({
      papers: [paper("P1"), paper("P2", "failed")],
      tab: "compare",
      scope: { mode: "manual", ids: ["P2"] },
    })
  );
  for (const item of items) {
    assert.equal(item.paperIds, null);
  }
});

test("isSafeSuggestion：拒绝破坏性与越界文本", () => {
  const readable = ["P1"];
  for (const word of ["删除", "移除", "清空", "生成正文", "续写", "扩写", "全文翻译", "润色"]) {
    const suggestion = { label: word, text: word + "论文", paperIds: null };
    assert.equal(G.isSafeSuggestion(suggestion, readable), false, "应拒绝: " + word);
  }
});

test("isSafeSuggestion：伪造 paper_id 被丢弃，真实可读 id 通过", () => {
  assert.equal(G.isSafeSuggestion({ label: "速读", text: "速读 P9", paperIds: ["P9"] }, ["P1"]), false);
  assert.equal(G.isSafeSuggestion({ label: "速读", text: "速读 P1", paperIds: ["P1"] }, ["P1"]), true);
  assert.equal(G.isSafeSuggestion({ label: "梳理", text: "梳理主题", paperIds: null }, ["P1"]), true);
});

test("返回的 paperIds 只含真实可读 id", () => {
  const items = G.deriveSuggestions(
    input({
      papers: [paper("P1"), paper("P2"), paper("P3", "failed")],
      tab: "compare",
      scope: { mode: "manual", ids: ["P1", "P2", "P3"] },
    })
  );
  const readable = new Set(["P1", "P2"]);
  for (const item of items) {
    if (item.paperIds === null) continue;
    for (const id of item.paperIds) assert.equal(readable.has(id), true, "含不可读 id: " + id);
  }
});

test("rotateCursor：环形推进并处理负值", () => {
  assert.equal(G.rotateCursor(0, 6, 3), 3);
  assert.equal(G.rotateCursor(4, 6, 3), 1);
  assert.equal(G.rotateCursor(-3, 6, 3), 0);
  assert.equal(G.rotateCursor(0, 0, 3), 0);
});

test("rotateAndTake：候选充足时批内零重复", () => {
  const pool = Array.from({ length: 6 }, (_, i) => ({ id: "c" + i }));
  const { picked, exhausted } = G.rotateAndTake(pool, 0, 3, []);
  assert.equal(picked.length, 3);
  assert.equal(new Set(picked.map((item) => item.id)).size, 3);
  assert.equal(exhausted, false);
});

test("rotateAndTake：排除导致不足时循环回填并标记 exhausted", () => {
  const pool = [{ id: "a" }, { id: "b" }, { id: "c" }];
  const { picked, exhausted } = G.rotateAndTake(pool, 0, 3, ["a"]);
  assert.equal(picked.length, 3);
  assert.equal(new Set(picked.map((item) => item.id)).size, 3);
  assert.equal(exhausted, true);
});

test("连续 5 次换一批与上一批零重复", () => {
  const papers = ["P1", "P2", "P3", "P4", "P5", "P6"].map((id) => paper(id));
  const base = input({
    papers,
    tab: "qa",
    scope: { mode: "manual", ids: ["P1", "P2", "P3", "P4", "P5", "P6"] },
  });
  let cursor = 0;
  let exclude = [];
  let previous = null;
  for (let round = 0; round < 5; round += 1) {
    const items = G.deriveSuggestions(Object.assign({}, base, { cursor, exclude }));
    const ids = items.map((item) => item.id);
    if (previous) {
      for (const id of ids) assert.equal(previous.has(id), false, "与上一批重复: " + id);
    }
    previous = new Set(ids);
    exclude = ids.slice();
    cursor = G.rotateCursor(cursor, 6, 3);
  }
});

test("非法 input 返回空数组", () => {
  assert.deepEqual(G.deriveSuggestions(null), []);
  assert.deepEqual(G.deriveSuggestions("x"), []);
  assert.deepEqual(G.deriveSuggestions(42), []);
});