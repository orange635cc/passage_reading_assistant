// r11 L1：任务登记纯逻辑断言（node --test，零依赖零构建）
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

const TR = await import("../static/js/task_registry.js");
const BS = await import("../static/js/batch_state.js");

const A = "b_20261203000000_aaaa";
const B = "b_20261203000000_bbbb";

function reset() {
  memory.clear();
  BS.disposeBatchState(A);
  BS.disposeBatchState(B);
}

test("四态推进与非法状态拒绝（AT-02）", () => {
  reset();
  TR.registerTask({ batchId: A, taskId: "t_1", action: "card", paperIds: ["P1"] });
  let entry = TR.updateTaskEntry(A, "t_1", { status: "running" });
  assert.equal(entry.status, "running");
  entry = TR.updateTaskEntry(A, "t_1", {
    status: "completed",
    resultRef: { paperId: "P1" },
  });
  assert.equal(entry.status, "completed");
  assert.equal(entry.resultRef.paperId, "P1");
  assert.throws(() => TR.updateTaskEntry(A, "t_1", { status: "bogus" }));
});

test("查重：同集合命中、不同集合不误伤（UF-02）", () => {
  reset();
  TR.registerTask({ batchId: A, taskId: "t_a", action: "card", paperIds: ["P1"] });
  assert.equal(TR.hasActiveTask(A, "card", ["P1"]), true);
  assert.equal(TR.hasActiveTask(A, "card", ["P2"]), false);
  assert.equal(TR.hasActiveTask(A, "compare", ["P1"]), false);
  TR.updateTaskEntry(A, "t_a", { status: "completed" });
  assert.equal(TR.hasActiveTask(A, "card", ["P1"]), false);
});

test("32 条上限淘汰最旧终态（AT-02）", () => {
  reset();
  for (let i = 0; i < 35; i += 1) {
    TR.registerTask({
      batchId: A,
      taskId: "t_" + i,
      action: "card",
      paperIds: ["P" + (i % 5)],
    });
    TR.updateTaskEntry(A, "t_" + i, { status: "completed" });
  }
  const list = TR.listBatchTasks(A);
  assert.equal(list.length, 32);
  assert.equal(list.some((t) => t.taskId === "t_0"), false);
});

test("刷新恢复：首轮终态收编不二次轮询（AT 异常 1）", async () => {
  reset();
  TR.registerTask({ batchId: A, taskId: "t_done", action: "card", paperIds: ["P1"] });
  TR.setFetchTaskAdapter(async () => ({ status: "completed", result: {} }));
  let pollCount = 0;
  TR.setPollTaskAdapter(() => {
    pollCount += 1;
    return { promise: Promise.resolve({}), cancel: () => {} };
  });
  const terminals = [];
  const cancel = await TR.resumeBatchTasks(A, {
    onUpdate: () => {},
    onTerminal: (e) => terminals.push(e.taskId + ":" + e.status),
  });
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(pollCount, 0, "首轮终态不再轮询");
  assert.equal(TR.listBatchTasks(A)[0].status, "completed");
  cancel();
});

test("刷新恢复：404 → lost（AT 异常 2 无限轮询防线）", async () => {
  reset();
  TR.registerTask({ batchId: A, taskId: "t_lost", action: "card", paperIds: ["P1"] });
  TR.setFetchTaskAdapter(async () => {
    throw new Error("404 not found");
  });
  const cancel = await TR.resumeBatchTasks(A, { onTerminal: () => {} });
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(TR.listBatchTasks(A)[0].status, "lost");
  cancel();
});

test("轮询 reject → failed 不重试（AT-03 附属）", async () => {
  reset();
  TR.registerTask({ batchId: A, taskId: "t_rej", action: "card", paperIds: ["P1"] });
  TR.setFetchTaskAdapter(async () => ({ status: "running" }));
  TR.setPollTaskAdapter(() => ({
    promise: Promise.reject(new Error("poll aborted")),
    cancel: () => {},
  }));
  const cancel = await TR.resumeBatchTasks(A, { onTerminal: () => {} });
  await new Promise((r) => setTimeout(r, 10));
  const entry = TR.listBatchTasks(A)[0];
  assert.equal(entry.status, "failed");
  assert.equal(entry.failureNote, "轮询中断");
  cancel();
});

test("归属固定（AT-01/AT-06）：回调只写源批次键，切换 mock route 不受污染", async () => {
  reset();
  TR.registerTask({ batchId: A, taskId: "t_own", action: "card", paperIds: ["P1"] });
  TR.setFetchTaskAdapter(async () => ({ status: "running" }));
  TR.setPollTaskAdapter((tid, opts) => ({
    promise: new Promise((resolve) =>
      setTimeout(() => resolve({ status: "completed", result: {} }), 5)
    ),
    cancel: () => {},
  }));
  const cancel = await TR.resumeBatchTasks(A, { onTerminal: () => {} });
  // 轮询期间向 B 写入自己的状态（模拟用户切换批次）
  BS.updateBatchState(B, { tab: "meta" });
  await new Promise((r) => setTimeout(r, 30));
  assert.equal(
    TR.listBatchTasks(A).some((t) => t.taskId === "t_own" && t.status === "completed"),
    true
  );
  assert.equal(TR.listBatchTasks(B).some((t) => t.taskId === "t_own"), false);
  assert.equal(BS.getBatchState(B).tab, "meta");
  cancel();
});

test("cancel 后登记保留（AT-03：切换不取消任务本体）", async () => {
  reset();
  TR.registerTask({ batchId: A, taskId: "t_keep", action: "card", paperIds: ["P1"] });
  TR.setFetchTaskAdapter(async () => ({ status: "running" }));
  let cancelled = false;
  TR.setPollTaskAdapter(() => ({
    promise: new Promise(() => {}),
    cancel: () => {
      cancelled = true;
    },
  }));
  const cancel = await TR.resumeBatchTasks(A, { onTerminal: () => {} });
  cancel();
  assert.equal(cancelled, true);
  assert.equal(TR.listBatchTasks(A).length, 1);
  assert.equal(TR.listBatchTasks(A)[0].status, "running");
});
test("r15 终态透传：首轮终态第二参数为完整 task（含 result）", async () => {
  reset();
  TR.registerTask({ batchId: A, taskId: "t_first", action: "card", paperIds: ["P1"] });
  const firstTask = { status: "completed", result: { card_id: "c_1" } };
  TR.setFetchTaskAdapter(async () => firstTask);
  const captured = [];
  const cancel = await TR.resumeBatchTasks(A, {
    onTerminal: (entry, task) => captured.push({ entry, task }),
  });
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(captured.length, 1);
  assert.equal(captured[0].entry.status, "completed");
  assert.deepEqual(captured[0].task, firstTask);
  cancel();
});

test("r15 终态透传：轮询终态第二参数为完整 task（含 result）", async () => {
  reset();
  TR.registerTask({ batchId: A, taskId: "t_poll", action: "compare", paperIds: ["P1", "P2"] });
  TR.setFetchTaskAdapter(async () => ({ status: "running" }));
  const terminalTask = { status: "completed", result: { table_id: "t_1" } };
  TR.setPollTaskAdapter(() => ({
    promise: Promise.resolve(terminalTask),
    cancel: () => {},
  }));
  const captured = [];
  const cancel = await TR.resumeBatchTasks(A, {
    onTerminal: (entry, task) => captured.push({ entry, task }),
  });
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(captured.length, 1);
  assert.equal(captured[0].entry.status, "completed");
  assert.deepEqual(captured[0].task, terminalTask);
  cancel();
});

test("r15 终态透传：404 → lost 且第二参数为 null", async () => {
  reset();
  TR.registerTask({ batchId: A, taskId: "t_gone", action: "card", paperIds: ["P1"] });
  TR.setFetchTaskAdapter(async () => {
    throw new Error("404 not found");
  });
  const captured = [];
  const cancel = await TR.resumeBatchTasks(A, {
    onTerminal: (entry, task) => captured.push({ entry, task }),
  });
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(captured.length, 1);
  assert.equal(captured[0].entry.status, "lost");
  assert.equal(captured[0].task, null);
  cancel();
});