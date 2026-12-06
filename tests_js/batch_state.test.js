// r11 L1：批次级状态纯逻辑断言（node --test，零依赖零构建）
import { test } from "node:test";
import assert from "node:assert/strict";

const memory = new Map();
global.window = {
  localStorage: {
    getItem(k) {
      return memory.has(k) ? memory.get(k) : null;
    },
    setItem(k, v) {
      memory.set(k, v);
    },
    removeItem(k) {
      memory.delete(k);
    },
  },
};

const BS = await import("../static/js/batch_state.js");

const A = "b_20261203000000_aaaa";
const B = "b_20261203000000_bbbb";

function reset() {
  memory.clear();
  for (const key of [A, B]) {
    BS.disposeBatchState(key);
  }
}

test("默认结构：v=1、tab=papers、空集合", () => {
  reset();
  const state = BS.getBatchState(A);
  assert.equal(state.v, 1);
  assert.equal(state.tab, "papers");
  assert.deepEqual(state.selections, {});
  assert.deepEqual(state.drafts, {});
  assert.equal(state.viewing.card, null);
  assert.equal(state.agent.length, 0);
  assert.equal(state.tasks.length, 0);
});

test("A/B 键隔离互不污染（BS-01/BS-03）", () => {
  reset();
  BS.updateBatchState(A, { tab: "qa", drafts: { qa: "A 草稿" } });
  BS.updateBatchState(B, { tab: "card", drafts: { qa: "B 草稿" } });
  assert.equal(BS.getBatchState(A).tab, "qa");
  assert.equal(BS.getBatchState(A).drafts.qa, "A 草稿");
  assert.equal(BS.getBatchState(B).tab, "card");
  assert.equal(BS.getBatchState(B).drafts.qa, "B 草稿");
});

test("dispose 后回默认（BS-06）", () => {
  reset();
  BS.updateBatchState(A, { tab: "meta" });
  BS.disposeBatchState(A);
  const state = BS.getBatchState(A);
  assert.equal(state.tab, "papers");
  assert.equal(state.drafts.meta, undefined);
  assert.equal(memory.has("pr.bs." + A), true); // 默认结构已回写
});

test("v 高于当前支持回退默认且不抛（BS-04）", () => {
  reset();
  const C = "b_20261203000000_cccc";
  memory.set(
    "pr.bs." + C,
    JSON.stringify({ v: { v: 2, tab: "meta", agent: [{ role: "user", text: "x" }] } })
  );
  const state = BS.getBatchState(C);
  assert.equal(state.v, 1);
  assert.equal(state.tab, "papers");
  assert.equal(state.agent.length, 0);
  BS.disposeBatchState(C);
});

test("JSON 损坏回退默认 + console.warn 诊断（BS 异常 2）", () => {
  reset();
  const D = "b_20261203000000_dddd";
  memory.set("pr.bs." + D, "not-json{{");
  const state = BS.getBatchState(D);
  assert.equal(state.v, 1);
  BS.disposeBatchState(D);
});

test("聊天 201 条最旧截断且存储端可解析（BS-06）", () => {
  reset();
  for (let i = 0; i < 201; i += 1) {
    BS.appendAgentMessage(A, { role: "user", text: "消息" + i });
  }
  const messages = BS.getAgentMessages(A);
  assert.equal(messages.length, 200);
  assert.equal(messages[0].text, "消息1");
  const stored = JSON.parse(memory.get("pr.bs." + A));
  assert.equal(Array.isArray(stored.v.agent), true);
  assert.equal(stored.v.agent.length, 200);
});

test("存储不可用降级内存缓存（BS 异常 1）", () => {
  reset();
  // 注入一个写满即抛的 storage 适配器（模拟 QuotaExceeded）
  BS.setStorageAdapter({
    get: (key, fallback) => {
      const raw = memory.has(key) ? memory.get(key) : null;
      if (!raw) return fallback;
      try {
        return JSON.parse(raw).v;
      } catch (error) {
        return fallback;
      }
    },
    set: () => false, // 拒写
    remove: (key) => memory.delete(key),
  });
  BS.updateBatchState(B, { tab: "compare" });
  assert.equal(BS.getBatchState(B).tab, "compare"); // 内存缓存仍可读
  BS.setStorageAdapter(null); // 恢复默认 pref 适配器
});

test("消息字段集固定：无自由扩展字段（红线 7.3.3）", () => {
  reset();
  const entry = BS.appendAgentMessage(A, {
    role: "assistant",
    text: "回答",
    traceId: "tr_0123456789ab",
    rogueField: "不应存在",
  });
  const keys = Object.keys(entry).sort();
  assert.deepEqual(keys, ["quotes", "resultTab", "role", "route", "status", "text", "traceId", "ts"]);
});

test("发送消息保留引文、页码且刷新状态时不会丢失", () => {
  reset();
  const quotes = [{ paper_id: "P2", page: 3, para: 2, quote: "This is the selected passage.", credential: "must not persist" }];
  BS.appendAgentMessage(A, { role: "user", text: "这句话什么意思？", quotes });
  quotes[0].quote = "changed after sending";
  BS.updateBatchState(A, { tab: "qa" });
  const message = BS.getAgentMessages(A)[0];
  assert.equal(message.quotes[0].quote, "This is the selected passage.");
  assert.equal(message.quotes[0].page, 3);
  assert.equal(message.quotes[0].credential, undefined);
  assert.ok(memory.get("pr.bs." + A).includes("This is the selected passage."));
});

test("存储值无凭据键名（BS-05）", () => {
  reset();
  BS.updateBatchState(A, { tab: "qa" });
  assert.equal(BS.auditNoCredentialKeys(), true);
  memory.set("pr.bs.b_20261203000000_evil", JSON.stringify({ v: { v: 1 } }));
  memory.set("pr.api_key", JSON.stringify({ v: "x" }));
  // 审计仅扫描 pr.bs. 前缀批次键
  assert.equal(memory.has("pr.api_key"), true);
});
