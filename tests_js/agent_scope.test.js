// r13 L1：论文范围纯函数断言（node --test，零依赖零构建）
import { test } from "node:test";
import assert from "node:assert/strict";

const S = await import("../static/js/agent_scope.js");

test("normalizeAgentScope：null/undefined/非数组回 null", () => {
  assert.equal(S.normalizeAgentScope(null), null);
  assert.equal(S.normalizeAgentScope(undefined), null);
  assert.equal(S.normalizeAgentScope("P1"), null);
  assert.equal(S.normalizeAgentScope(42), null);
});

test("normalizeAgentScope：去重保序、剔空、保留 []", () => {
  assert.deepEqual(S.normalizeAgentScope([]), []);
  assert.deepEqual(S.normalizeAgentScope(["P1", "P1", "", 3]), ["P1"]);
  assert.deepEqual(S.normalizeAgentScope([" P1 ", "P2", "P1"]), ["P1", "P2"]);
});

test("computePassiveScope：viewing.card 优先于 compare/qa", () => {
  const ctx = {
    viewing: { card: "P1" },
    selections: { compare: ["P2"], qa: ["P3"] },
  };
  assert.deepEqual(S.computePassiveScope(ctx), ["P1"]);
});

test("computePassiveScope：无 viewing 时 compare 优先 qa，再回 selections 数组", () => {
  assert.deepEqual(
    S.computePassiveScope({ selections: { compare: ["P2"], qa: ["P3"] } }),
    ["P2"]
  );
  assert.deepEqual(S.computePassiveScope({ selections: { qa: ["P3"] } }), ["P3"]);
  assert.deepEqual(S.computePassiveScope({ selections: ["P4"] }), ["P4"]);
  assert.equal(S.computePassiveScope({}), null);
});

test("computePassiveScope：返回副本，不原地修改输入", () => {
  const compare = ["P2"];
  const out = S.computePassiveScope({ selections: { compare } });
  out.push("X");
  assert.deepEqual(compare, ["P2"]);
});

test("resolvePaperScope：未启用走被动链并按可读过滤", () => {
  const r = S.resolvePaperScope(null, ["P1", "P9"], ["P1"]);
  assert.equal(r.mode, "passive");
  assert.deepEqual(r.ids, ["P1"]);
  assert.deepEqual(r.stale, []);

  const none = S.resolvePaperScope(null, ["P1"], []);
  assert.equal(none.mode, "passive");
  assert.equal(none.ids, null);
});

test("resolvePaperScope：手动非空覆盖被动", () => {
  const r = S.resolvePaperScope(["P1", "P2"], ["P3"], ["P1", "P2", "P3"]);
  assert.equal(r.mode, "manual");
  assert.deepEqual(r.ids, ["P1", "P2"]);
});

test("resolvePaperScope：已清空与全部失效均为 empty 且 ids=null", () => {
  const cleared = S.resolvePaperScope([], ["P1"], ["P1"]);
  assert.equal(cleared.mode, "empty");
  assert.equal(cleared.ids, null);
  assert.equal(cleared.reason, "cleared");

  const stale = S.resolvePaperScope(["P9"], null, ["P1"]);
  assert.equal(stale.mode, "empty");
  assert.equal(stale.ids, null);
  assert.equal(stale.reason, "all_stale");
  assert.deepEqual(stale.stale, ["P9"]);
});

test("resolvePaperScope：部分失效保留有效项并记录 stale", () => {
  const r = S.resolvePaperScope(["P1", "P9"], null, ["P1"]);
  assert.equal(r.mode, "manual");
  assert.deepEqual(r.ids, ["P1"]);
  assert.deepEqual(r.stale, ["P9"]);
});

test("resolvePaperScope：非法输入回 invalid 且不抛", () => {
  const r = S.resolvePaperScope("oops", ["P1"], ["P1"]);
  assert.equal(r.mode, "empty");
  assert.equal(r.ids, null);
  assert.equal(r.reason, "invalid");
});

test("pruneAgentScope：null 保持 null；保留有效项并列出 removed", () => {
  assert.deepEqual(S.pruneAgentScope(null, ["P1"]), { scope: null, removed: [] });
  const r = S.pruneAgentScope(["P1", "P9", "P1"], ["P1"]);
  assert.deepEqual(r.scope, ["P1"]);
  assert.deepEqual(r.removed, ["P9"]);
});

test("pruneAgentScope：全部失效转 []；输入不被原地修改", () => {
  const input = ["P9"];
  const r = S.pruneAgentScope(input, ["P1"]);
  assert.deepEqual(r.scope, []);
  assert.deepEqual(r.removed, ["P9"]);
  assert.deepEqual(input, ["P9"]);
});

test("A/B 批次互相独立（由调用方传入不同 agentScope）", () => {
  const a = S.resolvePaperScope(["P1"], null, ["P1", "P2"]);
  const b = S.resolvePaperScope(["P2"], null, ["P1", "P2"]);
  assert.deepEqual(a.ids, ["P1"]);
  assert.deepEqual(b.ids, ["P2"]);
});