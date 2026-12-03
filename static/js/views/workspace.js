// r11 批次工作空间容器（spec WS-01~05 / design 2.5）：
// 顶栏两层（返回+批次信息 / 五选项卡）+ 中央主区域 + 右侧常驻 Agent 面板。
// 面板容器在主区域外——选项卡切换仅主区域重挂，面板永不随选项卡销毁（AP-08）。
import { el } from "../dom.js";
import { get, describeError } from "../api.js";
import { emptyState } from "../components/empty.js";
import { toastError } from "../components/toast.js";
import { fmtStatus, statusClass } from "../fmt.js";
import { TABS } from "../route_core.js";
import { getBatchState, updateBatchState, setViewing } from "../batch_state.js";
import { resumeBatchTasks, setPollTaskAdapter, setFetchTaskAdapter } from "../task_registry.js";
import { createAgentPanel } from "../components/agent_panel.js";
import { pollTask } from "../api.js";
import * as papers from "./papers.js";
import * as qa from "./qa.js";
import * as card from "./card.js";
import * as compare from "./compare.js";
import * as meta from "./meta.js";

// 选项卡清单、视图映射与标签（单点可调，spec 5.4.2）
const TAB_VIEWS = { papers, qa, card, compare, meta };
const TAB_LABELS = {
  papers: "论文管理",
  qa: "问答",
  card: "速读卡",
  compare: "文献比较",
  meta: "元数据",
};

export async function mount(container, ctx) {
  const route = ctx.route;
  const batchId = route.batchId;
  const panelContext = {
    batchId,
    topic: null,
    tab: route.tab || null,
    viewing: null,
    selections: null,
  };

  // --- 加载批次详情（缺失→回首页兜底）---
  let batch;
  try {
    batch = await get("/api/v1/batches/" + encodeURIComponent(batchId));
  } catch (error) {
    toastError(error);
    ctx.goHome();
    return null;
  }
  panelContext.topic = batch.topic;

  // --- 骨架：两行两列 grid（顶栏 + 选项卡 + 主区域 + 面板列）---
  const workspace = el("div", { class: "app-workspace" });
  container.className = "app app-workspace-host";
  container.replaceChildren(workspace);

  const papersState = (batch.papers || []).length;
  const processing = (batch.papers || []).filter((p) => p.status === "parsing").length;
  const failed = (batch.papers || []).filter((p) => p.status === "failed" || p.status === "unsupported").length;

  // 顶栏第一层（WS-01：返回 + 主题 + 论文数量/状态）
  const topbar = el("div", { class: "ws-topbar" }, [
    el("button", { class: "btn btn-sm", type: "button", text: "← 批次首页", onClick: () => ctx.goHome() }),
    el("span", { class: "ws-topic", text: batch.topic || "未命名批次" }),
    el("span", { class: "small muted", text: "论文 " + papersState + " 篇" }),
    processing
      ? el("span", { class: "badge badge-pending", text: "解析中 " + processing })
      : null,
    failed
      ? el("span", { class: "badge badge-failed", text: "异常 " + failed })
      : papersState
        ? el("span", { class: "badge badge-readable", text: "可读" })
        : el("span", { class: "badge", text: "未上传" }),
  ]);
  workspace.appendChild(topbar);

  // --- 选项卡（WS-02 / IQ-04 tablist 语义）---
  const state = getBatchState(batchId);
  const currentTab = TABS.includes(route.tab) ? route.tab : state.tab || "papers";

  const tabNav = el("div", { class: "ws-tabs", role: "tablist", "aria-label": "批次功能选项卡" });
  const mainArea = el("div", { class: "ws-main", role: "tabpanel", id: "ws-tabpanel" });
  workspace.appendChild(tabNav);
  workspace.appendChild(mainArea);

  // --- Agent 面板（主区域外常驻，AP-08 结构性保证）---
  const agentHost = el("aside", { class: "agent-panel", "aria-label": "阅读助手 Agent 面板" });
  const drawerMask = el("div", { class: "drawer-mask" });
  const panel = createAgentPanel({
    onNavigateTab: (tab) => ctx.switchTab(tab),
    onOpenResult: (tab, viewing) => {
      setViewing(batchId, viewing);
      ctx.switchTab(tab);
    },
    getRoute: ctx.getRoute,
    goHome: ctx.goHome,
  });
  workspace.appendChild(agentHost);
  workspace.appendChild(drawerMask);

  let cleanupMain = null;
  let resumeCancel = null;
  let tabToken = 0;

  // 抽屉与折叠控制（WS-03 / AP-02/03）
  const isNarrow = () => window.matchMedia("(max-width: 1024px)").matches;
  const applyPanelPrefs = () => {
    const prefs = ctx.panelPrefs();
    if (isNarrow()) {
      workspace.classList.remove("is-collapsed");
      agentHost.classList.remove("is-open");
      drawerMask.classList.remove("is-open");
      return;
    }
    workspace.classList.toggle("is-collapsed", prefs.collapsed);
  };

  const toggleDrawer = (open) => {
    agentHost.classList.toggle("is-open", open);
    drawerMask.classList.toggle("is-open", open);
    if (open) {
      const input = agentHost.querySelector("textarea, input");
      if (input) input.focus();
    } else {
      const trigger = document.getElementById("agent-drawer-btn");
      if (trigger) trigger.focus();
    }
  };
  drawerMask.addEventListener("click", () => toggleDrawer(false));
  agentHost.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && isNarrow()) {
      toggleDrawer(false);
    }
  });

  // 窄屏抽屉触发按钮（置于选项卡行）
  const drawerBtn = el("button", {
    class: "btn btn-sm ws-tab",
    type: "button",
    id: "agent-drawer-btn",
    text: "助手",
    "aria-expanded": "false",
    "aria-controls": "agent-panel",
    onClick: () => {
      const open = !agentHost.classList.contains("is-open");
      toggleDrawer(open);
      drawerBtn.setAttribute("aria-expanded", String(open));
    },
  });

  // 折叠/展开与宽度把手（桌面，WS-04）
  const collapseBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    text: ctx.panelPrefs().collapsed ? "展开助手" : "收起助手",
    "aria-label": "折叠或展开阅读助手面板",
    onClick: () => {
      const prefs = ctx.panelPrefs();
      ctx.savePanelPrefs({ collapsed: !prefs.collapsed });
      applyPanelPrefs();
      collapseBtn.textContent = !prefs.collapsed ? "展开助手" : "收起助手";
    },
  });
  topbar.appendChild(collapseBtn);

  const resizeHandle = el("div", { class: "agent-resize-handle", role: "separator", "aria-label": "拖拽调整助手面板宽度" });
  agentHost.appendChild(resizeHandle);
  resizeHandle.addEventListener("pointerdown", (event) => {
    if (isNarrow()) return;
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = agentHost.getBoundingClientRect().width;
    const onMove = (moveEvent) => {
      const next = Math.min(560, Math.max(280, startWidth + (startX - moveEvent.clientX)));
      document.documentElement.style.setProperty("--agent-w", next + "px");
    };
    const onUp = () => {
      document.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerup", onUp);
      const finalWidth = agentHost.getBoundingClientRect().width;
      ctx.savePanelPrefs({ width: Math.round(finalWidth) });
    };
    document.addEventListener("pointermove", onMove);
    document.addEventListener("pointerup", onUp);
  });

  // --- 选项卡渲染与主区域挂载 ---
  const renderTabs = (active) => {
    tabNav.replaceChildren();
    TABS.forEach((tab) => {
      const button = el("button", {
        class: "ws-tab" + (tab === active ? " is-active" : ""),
        type: "button",
        role: "tab",
        text: TAB_LABELS[tab],
        "aria-selected": tab === active ? "true" : "false",
        "aria-controls": "ws-tabpanel",
        onClick: () => switchTab(tab),
      });
      tabNav.appendChild(button);
    });
    tabNav.appendChild(drawerBtn);
  };

  const reportContext = () => {
    panel.setContext(panelContext);
  };

  const workspaceCtx = {
    batchId,
    workspace: {
      switchTab,
      reportViewing(viewing) {
        if (viewing) {
          setViewing(batchId, viewing);
          panelContext.viewing = viewing;
        }
        reportContext();
      },
      reportSelections(selections) {
        panelContext.selections = selections;
        reportContext();
      },
      goHome: ctx.goHome,
      openSettings: ctx.openSettings,
    },
  };

  async function mountMain(tab) {
    const token = ++tabToken;
    if (typeof cleanupMain === "function") {
      const previous = cleanupMain;
      cleanupMain = null;
      try {
        previous();
      } catch (error) {
        console.error("tab cleanup failed", error);
      }
    }
    mainArea.replaceChildren(el("div", { class: "loading", text: "加载中…" }));
    try {
      const view = TAB_VIEWS[tab] || papers;
      const result = await view.mount(mainArea, workspaceCtx);
      if (token !== tabToken) {
        if (typeof result === "function") {
          try {
            result();
          } catch (error) {
            console.error("stale tab cleanup failed", error);
          }
        }
        return;
      }
      cleanupMain = typeof result === "function" ? result : null;
    } catch (error) {
      if (token !== tabToken) return;
      console.error("tab mount failed", error);
      mainArea.replaceChildren(emptyState({
        title: "加载失败",
        text: describeError(error),
        actionLabel: "重试",
        onAction: () => mountMain(tab),
      }));
    }
  }

  async function switchTab(tab) {
    if (!TABS.includes(tab) || tab === currentTabRef) return;
    updateBatchState(batchId, { tab }); // 批次级记忆（BS-01）
    currentTabRef = tab;
    panelContext.tab = tab;
    renderTabs(tab);
    reportContext();
    await mountMain(tab);
  }
  let currentTabRef = currentTab;

  // --- 面板挂载与上下文发布（AP-04）---
  panel.mount(agentHost);
  panelContext.tab = currentTabRef;
  reportContext();

  // --- 任务恢复轮询（AT-04）：注入浏览器侧适配器 ---
  setPollTaskAdapter((taskId, options) => pollTask(taskId, options));
  setFetchTaskAdapter(async (taskId) => {
    const data = await get("/api/v1/tasks/" + encodeURIComponent(taskId));
    return data;
  });
  resumeCancel = await resumeBatchTasks(batchId, {
    onUpdate: () => {},
    onTerminal: (entry) => {
      panel.notifyTaskTerminal(batchId, entry);
    },
  });

  // --- 初始挂载 ---
  renderTabs(currentTabRef);
  await mountMain(currentTabRef);
  applyPanelPrefs();

  return () => {
    if (typeof cleanupMain === "function") {
      try {
        cleanupMain();
      } catch (error) {
        console.error("workspace main cleanup failed", error);
      }
    }
    if (typeof resumeCancel === "function") {
      resumeCancel(); // 取消轮询句柄，登记保留（AT-03）
    }
    if (typeof panel.destroy === "function") {
      panel.destroy();
    }
  };
}