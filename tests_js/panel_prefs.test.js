// r13 L1：面板偏好纯函数断言（node --test，零依赖零构建）
import { test } from "node:test";
import assert from "node:assert/strict";

let storageCalls = 0;
global.window = {
  localStorage: {
    getItem() {
      storageCalls += 1;
      return null;
    },
    setItem() {
      storageCalls += 1;
    },
    removeItem() {
      storageCalls += 1;
    },
  },
};

const P = await import("../static/js/panel_prefs.js");

test("normalizeMode：仅 sidebar/floating 合法", () => {
  assert.equal(P.normalizeMode("floating"), "floating");
  assert.equal(P.normalizeMode("sidebar"), "sidebar");
  for (const bad of [undefined, null, "foo", 1, {}, []]) {
    assert.equal(P.normalizeMode(bad), "sidebar");
  }
});

test("normalizePanelPrefs：缺省回默认结构", () => {
  const expected = { mode: "sidebar", collapsed: false, width: 340, floatingPosition: null };
  assert.deepEqual(P.normalizePanelPrefs(null), expected);
  assert.deepEqual(P.normalizePanelPrefs(undefined), expected);
  assert.deepEqual(P.normalizePanelPrefs({}), expected);
});

test("normalizePanelPrefs：旧字段 collapsed/width 原样保留", () => {
  const out = P.normalizePanelPrefs({ collapsed: true, width: 420 });
  assert.equal(out.collapsed, true);
  assert.equal(out.width, 420);
});

test("normalizePanelPrefs：width 夹取到 [280,560]，非法回 340", () => {
  assert.equal(P.normalizePanelPrefs({ width: 100 }).width, 280);
  assert.equal(P.normalizePanelPrefs({ width: 9999 }).width, 560);
  assert.equal(P.normalizePanelPrefs({ width: NaN }).width, 340);
  assert.equal(P.normalizePanelPrefs({ width: "420" }).width, 340);
});

test("normalizePanelPrefs：floatingPosition 仅接受有限数 {x,y}", () => {
  assert.equal(P.normalizePanelPrefs({ floatingPosition: { x: 10, y: 20 } }).floatingPosition !== null, true);
  assert.deepEqual(P.normalizePanelPrefs({ floatingPosition: { x: 10, y: 20 } }).floatingPosition, { x: 10, y: 20 });
  assert.equal(P.normalizePanelPrefs({ floatingPosition: { x: NaN, y: 0 } }).floatingPosition, null);
  assert.equal(P.normalizePanelPrefs({ floatingPosition: { x: 10 } }).floatingPosition, null);
  assert.equal(P.normalizePanelPrefs({ floatingPosition: "0,0" }).floatingPosition, null);
});

test("clampFloatingPosition：四角越界夹回 margin/topbar 内", () => {
  const viewport = { width: 1440, height: 900 };
  const size = { width: 360, height: 480 };
  assert.deepEqual(P.clampFloatingPosition({ x: -999, y: -999 }, viewport, size), { x: 8, y: 56 });
  assert.deepEqual(P.clampFloatingPosition({ x: 9999, y: 9999 }, viewport, size), { x: 1072, y: 412 });
});

test("clampFloatingPosition：非法坐标走默认右下锚点再夹取", () => {
  const viewport = { width: 1440, height: 900 };
  const size = { width: 360, height: 480 };
  assert.deepEqual(P.clampFloatingPosition({ x: NaN, y: 0 }, viewport, size), { x: 1064, y: 404 });
});

test("defaultFloatingPosition：两种视口下完全落在视口内", () => {
  const cases = [
    [{ width: 1440, height: 900 }, { width: 360, height: 480 }],
    [{ width: 375, height: 667 }, { width: 360, height: 480 }],
  ];
  for (const [viewport, size] of cases) {
    const pos = P.defaultFloatingPosition(viewport, size);
    assert.ok(pos.x >= 0 && pos.x + size.width <= viewport.width, "x 越界: " + pos.x);
    assert.ok(pos.y >= 0 && pos.y + size.height <= viewport.height, "y 越界: " + pos.y);
  }
});

test("偏好纯函数不触碰 localStorage", () => {
  storageCalls = 0;
  P.normalizePanelPrefs({ mode: "floating", width: 999, floatingPosition: { x: -1, y: -1 } });
  P.clampFloatingPosition({ x: -5, y: -5 }, { width: 800, height: 600 }, { width: 300, height: 400 });
  P.defaultFloatingPosition({ width: 800, height: 600 }, { width: 300, height: 400 });
  assert.equal(storageCalls, 0);
});
test("ORB_DRAG_THRESHOLD：默认阈值为 4", () => {
  assert.equal(P.ORB_DRAG_THRESHOLD, 4);
});

test("isClickGesture：阈值上下边界", () => {
  assert.equal(P.isClickGesture(0, 0), true);
  assert.equal(P.isClickGesture(4, 0), true);
  assert.equal(P.isClickGesture(0, 4), true);
  assert.equal(P.isClickGesture(2.8, 2.8), true, "hypot≈3.96 应视为点击");
  assert.equal(P.isClickGesture(3, 3), false, "hypot≈4.24 应视为拖动");
  assert.equal(P.isClickGesture(5, 0), false);
  assert.equal(P.isClickGesture(0, -5), false, "负位移按绝对值语义");
});

test("isClickGesture：自定义阈值生效，非法阈值回落 4", () => {
  assert.equal(P.isClickGesture(8, 0, 8), true);
  assert.equal(P.isClickGesture(9, 0, 8), false);
  assert.equal(P.isClickGesture(4, 0, NaN), true, "非法阈值回落默认 4");
  assert.equal(P.isClickGesture(5, 0, -1), false, "负阈值回落默认 4");
});

test("isClickGesture：非有限入参返回 false 且不触碰 localStorage", () => {
  storageCalls = 0;
  assert.equal(P.isClickGesture(NaN, 0), false);
  assert.equal(P.isClickGesture(0, NaN), false);
  assert.equal(P.isClickGesture(Infinity, 0), false);
  assert.equal(P.isClickGesture(0, -Infinity), false);
  assert.equal(storageCalls, 0);
});