// r11 路由核心纯函数（spec 增量 r11 HP-05 / design 2.4）：
// 两层路由 route = {page, batchId, tab} 的构造、校验与旧 pref 迁移。
// 零 DOM / 零 storage 依赖（读写由调用方注入），node --test 可直接 import。

export const PAGES = ["home", "workspace", "settings"];
export const TABS = ["papers", "qa", "card", "compare", "meta"];
export const SETTINGS_SUBS = ["storage", "settings", "lexicon"];

// 旧视图名 → route 迁移映射（单点可调；映射不到 → home）
export const LEGACY_VIEW_MAP = {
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

export function createRoute(page, batchId, tab) {
  return { page, batchId: batchId || null, tab: tab || null, sub: null };
}

export function normalizeRoute(candidate) {
  const route = { page: "home", batchId: null, tab: null, sub: null };
  if (!candidate || typeof candidate !== "object") return route;
  if (PAGES.includes(candidate.page)) {
    route.page = candidate.page;
  }
  if (typeof candidate.batchId === "string" && candidate.batchId) {
    route.batchId = candidate.batchId;
  }
  if (route.page === "workspace") {
    // workspace 必须有 batchId，否则回 home（HP-05）
    if (!route.batchId) {
      route.page = "home";
    } else if (TABS.includes(candidate.tab)) {
      route.tab = candidate.tab;
    } else {
      route.tab = "papers";
    }
  }
  if (route.page === "settings" && SETTINGS_SUBS.includes(candidate.sub)) {
    route.sub = candidate.sub;
  }
  return route;
}

export function migrateLegacyPrefs({ getPref, setPref }) {
  // 读取顺序：pr.route 命中且合法直接用；否则 pr.view+pr.currentBatch
  // 按映射表组装并写 pr.route；旧键保留不删（回滚兼容）。
  const existing = getPref("pr.route", null);
  if (existing && typeof existing === "object") {
    return normalizeRoute(existing);
  }
  const legacyView = getPref("pr.view", null);
  const batchId = getPref("pr.currentBatch", null);
  const mapped = LEGACY_VIEW_MAP[legacyView];
  if (!mapped) {
    const home = createRoute("home");
    setPref("pr.route", home);
    return home;
  }
  const route = normalizeRoute({
    page: mapped.page,
    batchId: mapped.page === "workspace" ? batchId : null,
    tab: mapped.tab || null,
    sub: mapped.sub || null,
  });
  setPref("pr.route", route);
  return route;
}

export function legacyNavigateTarget(viewName) {
  // 存量 navigate("settings"/"storage"/...) 字符串调用点兼容映射
  const mapped = LEGACY_VIEW_MAP[viewName];
  if (!mapped) return createRoute("home");
  if (mapped.page === "workspace") {
    // 字符串导航无批次上下文时落 home（不猜测批次）
    return { page: "workspace", batchId: null, tab: mapped.tab || null, sub: null };
  }
  return normalizeRoute({ page: mapped.page, sub: mapped.sub || null });
}