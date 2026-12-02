import { el } from "./dom.js";
import { configureBindings } from "./context.js";
import { appState, pref, setState } from "./store.js";
import { get, health, describeError } from "./api.js";
import { errorState, startupGuide } from "./components/empty.js";
import { toastError } from "./components/toast.js";
import { fmtBytes, fmtMode, fmtRatio } from "./fmt.js";
import * as batches from "./views/batches.js";
import * as overview from "./views/overview.js";
import * as upload from "./views/upload.js";
import * as agent from "./views/agent.js";
import * as qa from "./views/qa.js";
import * as card from "./views/card.js";
import * as compare from "./views/compare.js";
import * as meta from "./views/meta.js";
import * as storage from "./views/storage.js";
import * as settings from "./views/settings.js";
import * as lexicon from "./views/lexicon.js";

const VIEWS = {
  batches,
  overview,
  upload,
  agent,
  qa,
  card,
  compare,
  meta,
  storage,
  settings,
  lexicon,
};

const NAV = [
  { label: "阅读与整理" },
  { id: "batches", label: "批次" },
  { id: "overview", label: "总览" },
  { id: "upload", label: "上传" },
  { id: "agent", label: "阅读助手" },
  { id: "qa", label: "概念问答" },
  { id: "card", label: "速读卡" },
  { id: "compare", label: "对比表" },
  { id: "meta", label: "元数据" },
  { label: "工作区" },
  { id: "storage", label: "存储与备份" },
  { id: "settings", label: "运行设置" },
  { id: "lexicon", label: "术语表" },
];

const PERSISTED_VIEWS = ["overview", "agent", "qa", "card", "compare", "meta", "storage", "lexicon"];
const DEFAULT_VIEW = "overview";
const STATUS_INTERVAL_MS = 30000;

let currentView = DEFAULT_VIEW;
let cleanup = null;
let navToken = 0;
let statusTimer = null;
let statusSignature = "";
let booting = false;

function mainNode() {
  return document.getElementById("main");
}

function restoreView() {
  const stored = pref.get("pr.view", DEFAULT_VIEW);
  return PERSISTED_VIEWS.includes(stored) ? stored : DEFAULT_VIEW;
}

function getBatchId() {
  return appState.getState().batchId;
}

function setBatch(batchId) {
  const next = batchId || null;
  setState({ batchId: next });
  if (next) {
    pref.set("pr.currentBatch", next);
  } else {
    pref.remove("pr.currentBatch");
  }
}

function renderNav(activeView) {
  const nav = document.getElementById("nav");
  if (!nav) return;
  nav.replaceChildren();
  NAV.forEach((item) => {
    if (!item.id) {
      nav.appendChild(el("div", { class: "nav-group", text: item.label }));
      return;
    }
    const button = el("button", {
      class: "nav-btn",
      type: "button",
      text: item.label,
      onClick: () => navigate(item.id),
    });
    if (item.id === activeView) {
      button.setAttribute("aria-current", "page");
    }
    nav.appendChild(button);
  });
}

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
    el("span", { class: "badge badge-mode status-optional", text: fmtMode(data.mode) }),
    el("button", {
      class: data.offline ? "status-btn" : "status-btn is-danger",
      type: "button",
      text: data.offline ? "离线开启" : "离线关闭",
      title: data.offline ? "不发起任何外网请求" : "可能外发问题文本，点击查看设置",
      onClick: () => navigate("settings"),
    }),
    el("button", {
      class: usageClass + " status-optional",
      type: "button",
      text: "容量 " + fmtRatio(usage.ratio),
      title: fmtBytes(usage.used_bytes) + " / " + fmtBytes(usage.limit_bytes),
      onClick: () => navigate("storage"),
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
      onClick: () => navigate("settings"),
    })
  );
}

function showStartup() {
  const main = mainNode();
  if (!main) return;
  main.replaceChildren(startupGuide(() => bootstrap()));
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

async function restoreBatch() {
  const stored = pref.get("pr.currentBatch", null);
  if (!stored) {
    setBatch(null);
    return true;
  }
  try {
    await get("/api/v1/batches/" + encodeURIComponent(stored));
    setBatch(stored);
    return true;
  } catch (error) {
    setBatch(null);
    currentView = "batches";
    return false;
  }
}

async function navigate(view) {
  const target = VIEWS[view] ? view : DEFAULT_VIEW;
  currentView = target;
  if (PERSISTED_VIEWS.includes(target)) {
    pref.set("pr.view", target);
  }
  setState({ view: target, batchId: getBatchId(), error: null });
  renderNav(target);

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

  const main = mainNode();
  if (!main) return;
  main.replaceChildren(el("div", { class: "loading", text: "加载中…" }));

  try {
    const result = await VIEWS[target].mount(main);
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
    const heading = main.querySelector("h1");
    document.title = heading
      ? heading.textContent + " · 文献阅读与整理助手"
      : "文献阅读与整理助手";
  } catch (error) {
    if (token !== navToken) return;
    console.error("view mount failed", error);
    main.replaceChildren(
      errorState(error, {
        onRetry: () => navigate(target),
      })
    );
    toastError(error);
  }
}

async function bootstrap() {
  if (booting) return;
  booting = true;
  const main = mainNode();
  if (main) {
    main.replaceChildren(el("div", { class: "loading", text: "正在连接本地服务…" }));
  }
  try {
    const data = await refreshStatus({ silent: true });
    if (!data) {
      showStartup();
      return;
    }
    await restoreBatch();
    await navigate(currentView);
  } finally {
    booting = false;
  }
}

function installGlobalErrorHandlers() {
  window.addEventListener("error", (event) => {
    console.error("uncaught error", event.error || event.message);
    toastError({
      code: "E_WRITE_FAILED",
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
        : { code: "E_WRITE_FAILED", message: describeError(reason) }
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

function start() {
  installGlobalErrorHandlers();
  configureBindings({
    navigate,
    refreshStatus: () => refreshStatus({ silent: true }),
    setBatch,
    getBatchId,
  });
  currentView = restoreView();
  renderNav(currentView);
  renderStatus(null);
  startStatusPolling();
  bootstrap();
}

start();

