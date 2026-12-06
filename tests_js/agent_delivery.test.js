import test from "node:test";
import assert from "node:assert/strict";
import { deliverAgentResult, latestViewLoader } from "../static/js/agent_delivery.js";
import { commandForRef } from "../static/js/result_nav.js";

test("all four tools deliver full results to their feature tab on every completion", async () => {
  const cases = [
    ["rag_qa", { record_id: "q1", points: [{ text: "complete answer" }] }, "qa"],
    ["metadata_query", { items: [{ paper_id: "P1" }], total: 1 }, "meta"],
    ["speed_read", { card_id: "c1", header: { paper_id: "P1" }, sections: [] }, "card"],
    ["comparison", { table_id: "t1", cells: {} }, "compare"],
  ];
  for (const [route, result, tab] of cases) {
    const received = [];
    const open = async (ref, entity) => received.push([commandForRef(ref).tab, entity]);
    const data = { route, status: "success", result };
    await deliverAgentResult(data, open);
    await deliverAgentResult(data, open); // Same tab, same paper, fresh generation.
    assert.equal(received.length, 2);
    assert.equal(received[1][0], tab);
    assert.equal(received[1][1], result);
  }
});

test("failed and pending tasks never publish a completed result", async () => {
  for (const status of ["running", "failed", "rejected"]) {
    assert.equal(await deliverAgentResult({ route: "rag_qa", status, result: { record_id: "q1" } },
      () => assert.fail("must not display success")), false);
  }
});

test("older slow view cannot overwrite a new result and its listeners are cleaned", async () => {
  const loader = latestViewLoader();
  let release;
  let cleaned = false;
  const shown = [];
  const old = loader.load(() => new Promise((resolve) => { release = resolve; }), () => shown.push("old"));
  await loader.load(async () => null, () => shown.push("new result"));
  release(() => { cleaned = true; });
  await old;
  assert.deepEqual(shown, ["new result"]);
  assert.equal(cleaned, true);
});

test("leaving workspace prevents an in-flight view from being committed", async () => {
  const loader = latestViewLoader();
  let release;
  const pending = loader.load(() => new Promise((resolve) => { release = resolve; }), () => assert.fail("disposed view"));
  loader.cancel();
  release(null);
  await pending;
});
