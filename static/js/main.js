// r11 两层路由（spec 增量 r11 / design 2.4）：
// 首页（home）→ 批次工作空间（workspace，绑定 batch_id）→ 全局设置（settings）。
// route = {page, batchId, tab, sub}；旧 pr.view 显式迁移（保留旧键支持回滚）。
import { el } from "./dom.js";
import { configureBindings } from "./context.js";
import { appState, pref, setState } from "./store.js";
import { get, health, describeError } from "./api.js";
import { errorState, startupGuide } from "./components/empty.js";
import { toastError } from "./components/toast.js";
import { fmtBytes, fmtMode, fmtRatio } from "./fmt.js";
import {
  createRoute,
  normalizeRoute,
  migrateLegacyPrefs,
  legacyNavigateTarget,
  TABS,
  SETTINGS_SUBS,
} from "./route_core.js";
import * as home from "./views/home.js";
import * as workspace from "./views/workspace.js";
import * as storage from "./views/storage.js";
import * as settings from "./views/settings.js";
import * as lexicon from "./views/lexicon.js";
import { normalizePanelPrefs } from "./panel_prefs.js";

const SETTINGS_VIEWS = { storage, settings, lexicon };
const STATUS_INTERVAL_MS = 30000;
const AGENT_W_MIN = 280;
const AGENT_W_MAX = 560;

let route = createRoute("home");
let returnRoute = null; // 设置页来源记忆（内存态，HP-06）
let cleanup = null;
let navToken = 0;
let statusTimer = null;
let statusSignature = "";
let booting = false;

function appNode() {
  return document.getElementById("app");
}

function getBatchId() {
  return route.page === "workspace" ? route.batchId : null;
}

function setBatch(batchId) {
  // 兼容存量调用：设置全局当前批次（工作空间激活时有效）
  const next = batchId || null;
  setState({ batchId: next });
  if (next) {
    pref.set("pr.currentBatch", next);
  } else {
    pref.remove("pr.currentBatch");
  }
}

// --- 面板偏好（全局，非批次级）---
function loadPanelPrefs() {
  return normalizePanelPrefs(pref.get("pr.agentPanel", null));
}

function savePanelPrefs(patch) {
  const current = loadPanelPrefs();
  pref.set("pr.agentPanel", normalizePanelPrefs(Object.assign({}, current, patch)));
}

function applyPanelWidth(width) {
  document.documentElement.style.setProperty(
    "--agent-w",
    Math.min(AGENT_W_MAX, Math.max(AGENT_W_MIN, width)) + "px"
  );
}

// --- 导航（route 对象或旧视图字符串兼容）---
async function navigate(target) {
  let next;
  if (typeof target === "string") {
    const mapped = legacyNavigateTarget(target);
    next = normalizeRoute(
      mapped.page === "workspace"
        ? Object.assign({}, mapped, { batchId: route.batchId || appState.getState().batchId })
        : mapped
    );
    // 无批次上下文的 workspace 目标落 home（不猜测批次）
    if (mapped.page === "workspace" && !next.batchId) {
      next = createRoute("home");
    }
  } else {
    next = normalizeRoute(target);
  }
  await render(next, true);
}

function goHome() {
  return navigate(createRoute("home"));
}

function openBatch(batchId, tab) {
  setBatch(batchId);
  return navigate(
    normalizeRoute({ page: "workspace", batchId, tab: tab || null })
  );
}

function switchTab(tab) {
  if (route.page !== "workspace" || !TABS.includes(tab)) return Promise.resolve();
  return navigate(Object.assign({}, route, { tab }));
}

function openSettings(sub) {
  returnRoute = route;
  const target = { page: "settings", sub: sub || null };
  return navigate(target);
}

function closeSettings() {
  const target = returnRoute || createRoute("home");
  returnRoute = null;
  return navigate(target);
}

function getRoute() {
  return Object.assign({}, route);
}

// --- 渲染循环（navToken 令牌防过期挂载，cleanup 串行回收）---
async function render(next, persist) {
  route = next;
  if (persist) {
    pref.set("pr.route", next);
  }
  setState({
    view: next.page === "workspace" ? next.tab || "papers" : next.page,
    batchId: getBatchId(),
    error: null,
  });

  const token = ++navToken;
  if (typeof cleanup === "function") {
    const previous = cleanup;
    cleanup = null;
    try {
      previous();
    } catch (error) {
      console.error("view cleanup failed", error);
    }
  }

  const app = appNode();
  if (!app) return;
  app.className = "app " + (next.page === "workspace" ? "app-workspace-host" : "app-" + next.page);
  app.replaceChildren(el("div", { class: "loading", text: "加载中…" }));

  try {
    let result;
    if (next.page === "home") {
      result = await home.mount(app);
    } else if (next.page === "workspace") {
      result = await workspace.mount(app, {
        route: next,
        navigate,
        switchTab,
        goHome,
        openSettings,
        panelPrefs: loadPanelPrefs,
        savePanelPrefs,
        getRoute,
      });
    } else {
      result = await mountSettings(app, next);
    }
    if (token !== navToken) {
      if (typeof result === "function") {
        try {
          result();
        } catch (error) {
          console.error("stale view cleanup failed", error);
        }
      }
      return;
    }
    cleanup = typeof result === "function" ? result : null;
    const heading = app.querySelector("h1");
    document.title = heading
      ? heading.textContent + " · 文献阅读与整理助手"
      : "文献阅读与整理助手";
  } catch (error) {
    if (token !== navToken) return;
    console.error("view mount failed", error);
    app.replaceChildren(
      errorState(error, {
        onRetry: () => render(next, false),
      })
    );
    toastError(error);
  }
}

// --- 设置页（三子页 + 来源返回，HP-06 / tasks 4.3）---
async function mountSettings(app, next) {
  const cleanups = [];
  const page = el("section", { class: "stack" });
  app.replaceChildren(page);

  const currentSub = next.sub || "settings";
  const subNav = el("div", { class: "ws-tabs", role: "tablist", "aria-label": "设置子页" });
  SETTINGS_SUBS.forEach((sub) => {
    const label = { storage: "存储与备份", settings: "运行设置", lexicon: "术语表" }[sub];
    const button = el("button", {
      class: "ws-tab" + (sub === currentSub ? " is-active" : ""),
      type: "button",
      role: "tab",
      text: label,
      "aria-selected": sub === currentSub ? "true" : "false",
      onClick: () => navigate({ page: "settings", sub }),
    });
    subNav.appendChild(button);
  });
  const backButton = el("button", {
    class: "btn",
    type: "button",
    text: "← 返回",
    onClick: () => closeSettings(),
  });

  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "全局设置" }),
        el("p", { class: "page-sub", text: "运行设置、存储与备份与术语表（不属于任何批次）" }),
      ]),
      backButton,
    ])
  );
  page.appendChild(subNav);

  const panel = el("div", { class: "settings-body stack" });
  page.appendChild(panel);
  const view = SETTINGS_VIEWS[currentSub] || settings;
  const result = await view.mount(panel);
  if (typeof result === "function") {
    cleanups.push(result);
  }
  return () => {
    for (const fn of cleanups) {
      try {
        fn();
      } catch (error) {
        console.error("settings cleanup failed", error);
      }
    }
  };
}

// --- 状态区（沿用，导航目标改为 route 分发）---
function renderStatus(data) {
  const signature = data
    ? [data.mode, data.offline, data.storage && data.storage.level, data.version].join("|")
    : "disconnected";
  if (signature === statusSignature) return;
  statusSignature = signature;

  const area = document.getElementById("status-area");
  if (!area) return;
  if (!data) {
    area.replaceChildren(el("span", { class: "badge badge-failed", text: "未连接" }));
    return;
  }

  const usage = data.storage || {};
  const level = usage.level || "normal";
  const usageClass =
    level === "blocked"
      ? "status-btn is-danger"
      : level === "warn"
        ? "status-btn is-warn"
        : "status-btn";

  area.replaceChildren(
    el("span", { class: "badge badge-readable", text: "已连接" }),
    el("button", {
      class: "status-btn",
      type: "button",
      text: "模型设置",
      title: "查看模型连接设置",
      onClick: () => openSettings("settings"),
    }),
    el("button", {
      class: usageClass + " status-optional",
      type: "button",
      text: "容量 " + fmtRatio(usage.ratio),
      title: fmtBytes(usage.used_bytes) + " / " + fmtBytes(usage.limit_bytes),
      onClick: () => openSettings("storage"),
    }),
    el("button", {
      class: "status-btn status-optional mono",
      type: "button",
      text: "v" + data.version,
      title:
        "静态资源 " +
        (data.static_version || "—") +
        " · 监听 " +
        (data.listen || "—"),
      onClick: () => openSettings("settings"),
    })
  );
}

function showStartup() {
  const app = appNode();
  if (!app) return;
  app.replaceChildren(startupGuide(() => bootstrap()));
  document.title = "本地服务未启动 · 文献阅读与整理助手";
}

async function refreshStatus(options) {
  const silent = !!(options && options.silent);
  try {
    const data = await health();
    setState({ connected: true, health: data, error: null });
    renderStatus(data);
    return data;
  } catch (error) {
    setState({ connected: false, health: null });
    renderStatus(null);
    if (!silent) {
      showStartup();
    }
    return null;
  }
}

async function bootstrap() {
  if (booting) return;
  booting = true;
  const app = appNode();
  if (app) {
    app.replaceChildren(el("div", { class: "loading", text: "正在连接本地服务…" }));
  }
  try {
    const data = await refreshStatus({ silent: true });
    if (!data) {
      showStartup();
      return;
    }
    await render(route, false);
  } finally {
    booting = false;
  }
}

// 启动恢复：迁移旧 pref → 校验批次存在（E_NOT_FOUND 落 home，HP-05）
async function restoreRoute() {
  const candidate = migrateLegacyPrefs({
    getPref: (key, fallback) => pref.get(key, fallback),
    setPref: (key, value) => pref.set(key, value),
  });
  if (candidate.page !== "workspace" || !candidate.batchId) {
    return candidate;
  }
  try {
    await get("/api/v1/batches/" + encodeURIComponent(candidate.batchId));
    return candidate;
  } catch (error) {
    pref.set("pr.route", createRoute("home"));
    return createRoute("home");
  }
}

function installGlobalErrorHandlers() {
  window.addEventListener("error", (event) => {
    console.error("uncaught error", event.error || event.message);
    toastError({
      code: "E_SERVICE_DOWN",
      message: "页面发生异常，可重试当前操作",
    });
  });

  window.addEventListener("unhandledrejection", (event) => {
    const reason = event.reason;
    if (reason && (reason.name === "AbortError" || reason.name === "CancelError")) {
      return;
    }
    console.error("unhandled rejection", reason);
    toastError(
      reason && reason.code
        ? reason
        : { code: "E_SERVICE_DOWN", message: describeError(reason) }
    );
  });

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) {
      refreshStatus({ silent: true });
    }
  });
}

function startStatusPolling() {
  if (statusTimer) {
    window.clearInterval(statusTimer);
  }
  statusTimer = window.setInterval(() => {
    refreshStatus({ silent: true });
  }, STATUS_INTERVAL_MS);
}

async function start() {
  installGlobalErrorHandlers();
  configureBindings({
    navigate,
    refreshStatus: () => refreshStatus({ silent: true }),
    setBatch,
    getBatchId,
    goHome,
    openBatch,
    switchTab,
    openSettings,
    getRoute,
  });
  renderStatus(null);
  applyPanelWidth(loadPanelPrefs().width);
  const settingsButton = document.getElementById("global-settings-btn");
  if (settingsButton) {
    settingsButton.addEventListener("click", () => openSettings());
  }
  startStatusPolling();
  route = await restoreRoute();
  await bootstrap();
}

start();
