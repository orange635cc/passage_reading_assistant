// r11 L1：路由迁移纯逻辑断言（node --test，零依赖零构建）
import { test } from "node:test";
import assert from "node:assert/strict";

const RC = await import("../static/js/route_core.js");

const BID = "b_20261203000000_a1b2";

function makeStore(initial) {
  const store = new Map(Object.entries(initial || {}));
  return {
    getPref: (k, f) => (store.has(k) ? store.get(k) : f),
    setPref: (k, v) => store.set(k, v),
    store,
  };
}

test("pr.view 全枚举逐项映射正确", () => {
  const expectations = {
    overview: { page: "workspace", tab: "papers" },
    upload: { page: "workspace", tab: "papers" },
    batches: { page: "home" },
    agent: { page: "workspace", tab: "qa" },
    qa: { page: "workspace", tab: "qa" },
    card: { page: "workspace", tab: "card" },
    compare: { page: "workspace", tab: "compare" },
    meta: { page: "workspace", tab: "meta" },
    storage: { page: "settings", sub: "storage" },
    settings: { page: "settings", sub: "settings" },
    lexicon: { page: "settings", sub: "lexicon" },
  };
  for (const [view, expect] of Object.entries(expectations)) {
    const { getPref, setPref, store } = makeStore({
      "pr.view": view,
      "pr.currentBatch": BID,
    });
    const route = RC.migrateLegacyPrefs({ getPref, setPref });
    assert.equal(route.page, expect.page, view + " -> " + route.page);
    if (expect.tab) assert.equal(route.tab, expect.tab, view + " tab");
    if (expect.sub) assert.equal(route.sub, expect.sub, view + " sub");
    if (expect.page === "workspace") assert.equal(route.batchId, BID);
    assert.ok(store.has("pr.route"), view + " 写入 pr.route");
  }
});

test("非法视图名与空存储落 home（HP-05）", () => {
  const bad = makeStore({ "pr.view": "nonexistent" });
  assert.equal(RC.migrateLegacyPrefs(bad).page, "home");
  const empty = makeStore({});
  assert.equal(RC.migrateLegacyPrefs(empty).page, "home");
});

test("迁移后 pr.view 保留不删（回滚兼容，spec 5.5.1）", () => {
  const { getPref, setPref, store } = makeStore({
    "pr.view": "qa",
    "pr.currentBatch": BID,
  });
  RC.migrateLegacyPrefs({ getPref, setPref });
  assert.equal(store.get("pr.view"), "qa");
  assert.ok(store.has("pr.route"));
});

test("pr.route 命中且合法直接使用（不重迁移）", () => {
  const { getPref, setPref, store } = makeStore({
    "pr.route": { page: "workspace", batchId: BID, tab: "card" },
    "pr.view": "qa",
  });
  const route = RC.migrateLegacyPrefs({ getPref, setPref });
  assert.equal(route.page, "workspace");
  assert.equal(route.tab, "card");
  assert.equal(route.batchId, BID);
  assert.equal(store.get("pr.view"), "qa");
});

test("normalizeRoute：workspace 无批次回 home（HP-05）", () => {
  const route = RC.normalizeRoute({ page: "workspace", batchId: null, tab: "qa" });
  assert.equal(route.page, "home");
});

test("normalizeRoute：非法 tab 回 papers、非法 sub 置空", () => {
  const route = RC.normalizeRoute({ page: "workspace", batchId: BID, tab: "bogus" });
  assert.equal(route.tab, "papers");
  const settingsRoute = RC.normalizeRoute({ page: "settings", sub: "bogus" });
  assert.equal(settingsRoute.page, "settings");
  assert.equal(settingsRoute.sub, null);
});

test("createRoute/normalizeRoute 往返一致", () => {
  const route = RC.normalizeRoute(RC.createRoute("workspace", BID, "meta"));
  assert.deepEqual(route, { page: "workspace", batchId: BID, tab: "meta", sub: null });
});