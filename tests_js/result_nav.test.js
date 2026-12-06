// r15 组3：结果引用构造与导航命令纯函数断言（node --test，零依赖零构建）
// 修复前：自然语言速读/比较成功后不驱动功能区，结果仅内联在聊天流。
import { test } from "node:test";
import assert from "node:assert/strict";

const RN = await import("../static/js/result_nav.js");

test("同步响应：速读构造 card 引用", () => {
  const ref = RN.resultRefFromResponse("speed_read", {
    result: { header: { paper_id: "P1" } },
    result_id: "c_1",
  });
  assert.deepEqual(ref, { type: "card", paperId: "P1", cardId: "c_1" });
});

test("同步响应：比较构造 table 引用", () => {
  const ref = RN.resultRefFromResponse("comparison", {
    result: { table_id: "t_1" },
  });
  assert.deepEqual(ref, { type: "table", tableId: "t_1" });
});

test("同步响应：未知 route / 空数据返回 null", () => {
  assert.equal(RN.resultRefFromResponse("rag_qa", { result: {} }), null);
  assert.equal(RN.resultRefFromResponse("speed_read", null), null);
});

test("任务终态：card 用 task.paper_id 构造", () => {
  const ref = RN.resultRefFromTask("card", {
    paper_id: "P2",
    result: { card_id: "c_2" },
  });
  assert.deepEqual(ref, { type: "card", paperId: "P2", cardId: "c_2" });
});

test("任务终态：card 缺 paper_id 时用 fallback 回退", () => {
  const ref = RN.resultRefFromTask("card", {}, { paperId: "P3" });
  assert.equal(ref.type, "card");
  assert.equal(ref.paperId, "P3");
  assert.equal(ref.cardId, null);
});

test("任务终态：table 用 task.result.table_id 构造", () => {
  const ref = RN.resultRefFromTask("compare", {
    result: { table_id: "t_2" },
  });
  assert.deepEqual(ref, { type: "table", tableId: "t_2" });
});

test("任务终态：无可定位字段返回 null", () => {
  assert.equal(RN.resultRefFromTask("card", {}), null);
  assert.equal(RN.resultRefFromTask("compare", {}), null);
});

test("历史 trace：无 result_ref 返回 null（兼容回退）", () => {
  assert.equal(RN.resultRefFromTrace(null), null);
  assert.equal(RN.resultRefFromTrace({}), null);
  assert.deepEqual(
    RN.resultRefFromTrace({ result_ref: { type: "card", card_id: "c_9" } }),
    { type: "card", card_id: "c_9" }
  );
});

test("命令构造：card/table 映射到对应 tab 与 viewing", () => {
  assert.deepEqual(RN.commandForRef({ type: "card", paperId: "P1" }), {
    tab: "card",
    viewing: { card: "P1" },
  });
  assert.deepEqual(RN.commandForRef({ type: "table", tableId: "t_1" }), {
    tab: "compare",
    viewing: { table: "t_1" },
  });
  assert.equal(RN.commandForRef(null), null);
  assert.equal(RN.commandForRef({ type: "card" }), null);
});

test("防抖键：同引用稳定、异类型不同", () => {
  const a = RN.commandKey({ type: "card", paperId: "P1" });
  const b = RN.commandKey({ type: "card", paperId: "P1" });
  const c = RN.commandKey({ type: "table", tableId: "t_1" });
  assert.equal(a, b);
  assert.notEqual(a, c);
  assert.equal(RN.commandKey(null), "");
});

test("回滚开关默认为 true", () => {
  assert.equal(RN.NATURAL_SKILL_NAV_ENABLED, true);
});