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
import { commandForRef, resultRefFromTask } from "../result_nav.js";
import { latestViewLoader } from "../agent_delivery.js";
import { createAgentPanel } from "../components/agent_panel.js";
import { createSourceSidebar } from "../source_sidebar.js";
import { clampFloatingPosition, defaultFloatingPosition, isClickGesture } from "../panel_prefs.js";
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
  panelContext.papers = Array.isArray(batch.papers) ? batch.papers : [];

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
    onNavigateTab: async (tab, result) => {
      if (result) workspaceCtx.workspace.agentResults[tab] = result;
      await switchTab(tab, { force: true });
    },
    onOpenResult: (ref, result) => openResult(ref, result),
    getRoute: ctx.getRoute,
    goHome: ctx.goHome,
  });
  workspace.appendChild(agentHost);
  workspace.appendChild(drawerMask);

  // --- r13：悬浮形态宿主（FAB + 非模态小窗，DOM 迁移不重建面板）---
  const floatSlot = el("div", { class: "agent-float-slot" });
  const floatDragHandle = el("div", {
    class: "agent-float-drag-handle",
    "aria-label": "拖动移动助手窗口",
  });
  const floatCloseBtn = el("button", {
    class: "btn btn-sm agent-float-close",
    type: "button",
    "aria-label": "收起阅读助手",
    text: "收起",
    onClick: () => {
      toggleFloating(false);
      fab.focus();
    },
  });
  const floatWindow = el(
    "section",
    {
      class: "agent-float",
      id: "agent-floating-window",
      role: "dialog",
      "aria-label": "阅读助手悬浮窗",
      "aria-hidden": "true",
    },
    [floatDragHandle, floatCloseBtn, floatSlot]
  );
  const fab = el("button", {
    class: "agent-fab",
    type: "button",
    id: "agent-fab",
    "aria-label": "阅读助手悬浮球",
    "aria-expanded": "false",
    "aria-controls": "agent-floating-window",
    text: "助手",
  });
  fab.hidden = true;
  workspace.appendChild(fab);
  workspace.appendChild(floatWindow);

  let cleanupMain = null;
  let resumeCancel = null;
  let tabToken = 0;
  const viewLoader = latestViewLoader();
  let sourceView = null;

  // 抽屉、形态与折叠控制（WS-03 / AP-02/03 / r13 双形态）
  const isNarrow = () => window.matchMedia("(max-width: 1024px)").matches;
  const viewportSize = () => ({ width: window.innerWidth, height: window.innerHeight });

  const updateModeButtons = (mode) => {
    sidebarModeBtn.setAttribute("aria-pressed", String(mode === "sidebar"));
    floatingModeBtn.setAttribute("aria-pressed", String(mode === "floating"));
    fab.hidden = mode !== "floating";
  };

  const closeDrawer = () => {
    agentHost.classList.remove("is-open");
    drawerMask.classList.remove("is-open");
    drawerBtn.setAttribute("aria-expanded", "false");
  };

  const orbSize = () => {
    const rect = fab.getBoundingClientRect();
    return { width: rect.width || 48, height: rect.height || 48 };
  };

  const orbPosition = () => {
    const prefs = ctx.panelPrefs();
    const viewport = viewportSize();
    const size = orbSize();
    return prefs.floatingPosition
      ? clampFloatingPosition(prefs.floatingPosition, viewport, size)
      : defaultFloatingPosition(viewport, size);
  };

  const applyOrbPosition = () => {
    const pos = orbPosition();
    fab.style.left = pos.x + "px";
    fab.style.top = pos.y + "px";
    fab.style.right = "auto";
    fab.style.bottom = "auto";
  };

  const clampWindowPosition = () => {
    const rect = floatWindow.getBoundingClientRect();
    const size = { width: rect.width || 360, height: rect.height || 480 };
    const pos = clampFloatingPosition({ x: rect.left, y: rect.top }, viewportSize(), size);
    floatWindow.style.left = pos.x + "px";
    floatWindow.style.top = pos.y + "px";
  };

  const applyFloatingPosition = () => {
    const viewport = viewportSize();
    const rect = floatWindow.getBoundingClientRect();
    const size = { width: rect.width || 360, height: rect.height || 480 };
    const orb = orbPosition();
    const box = orbSize();
    const pos = clampFloatingPosition({ x: orb.x, y: orb.y }, viewport, size);
    floatWindow.style.left = pos.x + "px";
    floatWindow.style.top = pos.y + "px";
    const originX = Math.min(100, Math.max(0, ((orb.x - pos.x + box.width / 2) / size.width) * 100));
    const originY = Math.min(100, Math.max(0, ((orb.y - pos.y + box.height / 2) / size.height) * 100));
    floatWindow.style.setProperty("--agent-orb-origin-x", originX + "%");
    floatWindow.style.setProperty("--agent-orb-origin-y", originY + "%");
  };

  const toggleFloating = (open, options = {}) => {
    const next = typeof open === "boolean" ? open : !floatWindow.classList.contains("is-open");
    if (next && !workspace.classList.contains("is-floating")) return;
    const isOpen = floatWindow.classList.contains("is-open");
    const shouldFocus = options.focus !== false;
    if (next === isOpen) {
      if (!next && workspace.classList.contains("is-floating")) {
        fab.hidden = false;
        applyOrbPosition();
      }
      return;
    }
    if (next) {
      applyFloatingPosition();
      floatWindow.classList.add("is-open");
      floatWindow.setAttribute("aria-hidden", "false");
      fab.hidden = true;
      fab.setAttribute("aria-expanded", "true");
      if (shouldFocus) {
        window.requestAnimationFrame(() => {
          const input = floatWindow.querySelector("textarea, input");
          if (input) input.focus();
        });
      }
      return;
    }
    floatWindow.classList.remove("is-open");
    floatWindow.setAttribute("aria-hidden", "true");
    fab.setAttribute("aria-expanded", "false");
    if (!workspace.classList.contains("is-floating")) {
      fab.hidden = true;
      return;
    }
    fab.hidden = false;
    applyOrbPosition();
    if (shouldFocus) {
      window.requestAnimationFrame(() => fab.focus());
    }
  };

  const setPanelMode = (mode) => {
    const floating = mode === "floating";
    const hadFocusInside = agentHost.contains(document.activeElement);
    workspace.classList.toggle("is-floating", floating);
    toggleFloating(false, { focus: false });
    if (floating) {
      closeDrawer();
      if (agentHost.parentElement !== floatSlot) floatSlot.appendChild(agentHost);
      agentHost.classList.remove("is-open");
    } else {
      if (agentHost.parentElement !== workspace) workspace.insertBefore(agentHost, drawerMask);
      const prefs = ctx.panelPrefs();
      if (isNarrow()) {
        workspace.classList.remove("is-collapsed");
        agentHost.classList.remove("is-open");
        drawerMask.classList.remove("is-open");
      } else {
        workspace.classList.toggle("is-collapsed", prefs.collapsed);
      }
    }
    updateModeButtons(floating ? "floating" : "sidebar");
    ctx.savePanelPrefs({ mode: floating ? "floating" : "sidebar" });
    if (hadFocusInside && !agentHost.contains(document.activeElement)) {
      if (floating) {
        fab.focus();
      } else {
        const input = agentHost.querySelector("textarea, input");
        if (input) input.focus();
      }
    }
  };

  const applyPanelPrefs = () => {
    const prefs = ctx.panelPrefs();
    const mode = prefs.mode === "floating" ? "floating" : "sidebar";
    workspace.classList.toggle("is-floating", mode === "floating");
    toggleFloating(false, { focus: false });
    if (mode === "floating") {
      closeDrawer();
      if (agentHost.parentElement !== floatSlot) floatSlot.appendChild(agentHost);
      agentHost.classList.remove("is-open");
    } else if (isNarrow()) {
      workspace.classList.remove("is-collapsed");
      agentHost.classList.remove("is-open");
      drawerMask.classList.remove("is-open");
    } else {
      workspace.classList.toggle("is-collapsed", prefs.collapsed);
    }
    updateModeButtons(mode);
  };

  const toggleDrawer = (open, options = {}) => {
    if (open && workspace.classList.contains("is-floating")) return;
    if (open && sourceView) sourceView.close({ restoreFocus: false });
    agentHost.classList.toggle("is-open", open);
    drawerMask.classList.toggle("is-open", open);
    if (open) {
      const input = agentHost.querySelector("textarea, input");
      if (input) input.focus();
    } else if (options.focus !== false) {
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

  // --- r16：PDF 原文左栏（唯一入口，窄屏与 Agent 抽屉互斥）---
  sourceView = createSourceSidebar({
    host: workspace,
    batchId,
    onWillOpen: () => {
      if (isNarrow()) toggleDrawer(false, { focus: false });
    },
    onQuote: (quote) => {
      if (typeof panel.addQuote === "function") panel.addQuote(quote);
    },
    onClose: () => {
      workspace.querySelectorAll(".source-entry").forEach((node) => {
        node.setAttribute("aria-expanded", "false");
      });
    },
  });

  const openSource = (anchor) => {
    if (!anchor) return Promise.resolve();
    return sourceView.open(anchor);
  };
  const closeSource = (opts) => sourceView.close(opts);
  const readingPapers = (batch.papers || []).filter((paper) => paper.status === "readable");
  if (readingPapers.length) {
    const readingSelect = el("select", { class: "input", style: { maxWidth: "min(24rem, 40vw)" }, "aria-label": "选择要阅读的 PDF" }, readingPapers.map((paper) =>
      el("option", { value: paper.paper_id, text: paper.paper_id + " · " + (paper.title || "论文") })
    ));
    topbar.appendChild(el("div", { class: "row" }, [readingSelect, el("button", {
      class: "btn btn-sm btn-primary", type: "button", text: "阅读 PDF",
      onClick: () => openSource({ paper_id: readingSelect.value, page: 1, para: null, quote: "" }),
    })]));
  }

  const onOrbPointerDown = (event) => {
    if (!workspace.classList.contains("is-floating")) return;
    if (floatWindow.classList.contains("is-open")) return;
    event.preventDefault();
    const rect = fab.getBoundingClientRect();
    const startX = event.clientX;
    const startY = event.clientY;
    const originX = rect.left;
    const originY = rect.top;
    let moved = false;
    let lastPos = null;
    if (typeof fab.setPointerCapture === "function") {
      try {
        fab.setPointerCapture(event.pointerId);
      } catch (error) {
        // 捕获失败时退化为 document 级监听
      }
    }
    const onMove = (moveEvent) => {
      const dx = moveEvent.clientX - startX;
      const dy = moveEvent.clientY - startY;
      if (!moved && !isClickGesture(dx, dy)) {
        moved = true;
        fab.classList.add("is-dragging");
      }
      if (!moved) return;
      const pos = clampFloatingPosition(
        { x: originX + dx, y: originY + dy },
        viewportSize(),
        orbSize()
      );
      lastPos = pos;
      fab.style.left = pos.x + "px";
      fab.style.top = pos.y + "px";
      fab.style.right = "auto";
      fab.style.bottom = "auto";
    };
    const onUp = () => {
      document.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerup", onUp);
      document.removeEventListener("pointercancel", onCancel);
      fab.classList.remove("is-dragging");
      if (typeof fab.releasePointerCapture === "function") {
        try {
          fab.releasePointerCapture(event.pointerId);
        } catch (error) {
          // 已释放
        }
      }
      if (moved) {
        const pos =
          lastPos ||
          clampFloatingPosition({ x: originX, y: originY }, viewportSize(), orbSize());
        ctx.savePanelPrefs({ floatingPosition: pos });
        return;
      }
      toggleFloating(true);
    };
    const onCancel = () => {
      document.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerup", onUp);
      document.removeEventListener("pointercancel", onCancel);
      fab.classList.remove("is-dragging");
    };
    document.addEventListener("pointermove", onMove);
    document.addEventListener("pointerup", onUp);
    document.addEventListener("pointercancel", onCancel);
  };
  fab.addEventListener("pointerdown", onOrbPointerDown);
  fab.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    toggleFloating(!floatWindow.classList.contains("is-open"));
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

  const sidebarModeBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    text: "侧栏",
    "aria-label": "切换到侧栏形态",
    "aria-pressed": "true",
    onClick: () => setPanelMode("sidebar"),
  });
  const floatingModeBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    text: "悬浮",
    "aria-label": "切换到悬浮窗形态",
    "aria-pressed": "false",
    onClick: () => setPanelMode("floating"),
  });
  const modeSwitch = el("div", { class: "agent-mode-switch", role: "group", "aria-label": "助手面板形态" }, [
    sidebarModeBtn,
    floatingModeBtn,
  ]);
  topbar.appendChild(modeSwitch);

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

  // --- r13：悬浮窗拖动与位置记忆（决策之二）---
  const onFloatDragStart = (event) => {
    if (!workspace.classList.contains("is-floating")) return;
    if (!floatWindow.classList.contains("is-open")) return;
    event.preventDefault();
    const rect = floatWindow.getBoundingClientRect();
    const startX = event.clientX;
    const startY = event.clientY;
    const originX = rect.left;
    const originY = rect.top;
    let moved = false;
    if (typeof floatDragHandle.setPointerCapture === "function") {
      floatDragHandle.setPointerCapture(event.pointerId);
    }
    const onMove = (moveEvent) => {
      const dx = moveEvent.clientX - startX;
      const dy = moveEvent.clientY - startY;
      if (!moved && Math.sqrt(dx * dx + dy * dy) > 4) moved = true;
      if (!moved) return;
      floatWindow.style.left = originX + dx + "px";
      floatWindow.style.top = originY + dy + "px";
    };
    const onUp = () => {
      document.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerup", onUp);
      if (!moved) return;
      const finalRect = floatWindow.getBoundingClientRect();
      const pos = clampFloatingPosition(
        { x: finalRect.left, y: finalRect.top },
        viewportSize(),
        { width: finalRect.width, height: finalRect.height }
      );
      floatWindow.style.left = pos.x + "px";
      floatWindow.style.top = pos.y + "px";
      ctx.savePanelPrefs({ floatingPosition: pos });
    };
    document.addEventListener("pointermove", onMove);
    document.addEventListener("pointerup", onUp);
  };
  floatDragHandle.addEventListener("pointerdown", onFloatDragStart);

  const onFloatResize = () => {
    if (!workspace.classList.contains("is-floating")) return;
    if (floatWindow.classList.contains("is-open")) {
      clampWindowPosition();
    } else {
      applyOrbPosition();
    }
  };
  window.addEventListener("resize", onFloatResize);
  floatWindow.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.stopPropagation();
      toggleFloating(false);
      fab.focus();
      return;
    }
    if (event.key !== "Tab") return;
    const focusables = Array.from(
      floatWindow.querySelectorAll(
        'button, [href], input, textarea, select, [tabindex]:not([tabindex="-1"])'
      )
    ).filter(
      (node) =>
        !node.hidden &&
        !node.disabled &&
        node.getAttribute("aria-disabled") !== "true" &&
        !node.closest("[hidden]")
    );
    if (!focusables.length) return;
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      if (fab.hidden) return;
      event.preventDefault();
      fab.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      if (fab.hidden) return;
      event.preventDefault();
      fab.focus();
    }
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
      agentResults: {},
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
      openSource,
      closeSource,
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
      const staging = el("div", { class: "stack" });
      const result = await viewLoader.load(
        () => view.mount(staging, workspaceCtx),
        () => mainArea.replaceChildren(staging)
      );
      if (token !== tabToken) return;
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

  async function switchTab(tab, options) {
    if (!TABS.includes(tab)) return;
    if (tab === currentTabRef && !(options && options.force)) return;
    updateBatchState(batchId, { tab }); // 批次级记忆（BS-01）
    currentTabRef = tab;
    panelContext.tab = tab;
    renderTabs(tab);
    reportContext();
    await mountMain(tab);
  }
  let currentTabRef = currentTab;

  // r15：结果驱动功能区（单一出口）。同 tab 强制重挂，异 tab 切换。

  async function refreshTab(tab) {
    if (tab === currentTabRef) {
      await mountMain(tab);
      return;
    }
    await switchTab(tab, { force: true });
  }

  async function openResult(ref, result) {
    const cmd = commandForRef(ref);
    if (!cmd) return;
    if (result) workspaceCtx.workspace.agentResults[cmd.tab] = result;
    setViewing(batchId, cmd.viewing);
    panelContext.viewing = cmd.viewing;
    reportContext();
    if (cmd.tab === currentTabRef) {
      await refreshTab(cmd.tab);
    } else {
      await switchTab(cmd.tab, { force: true });
    }
  }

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
    onTerminal: (entry, task) => {
      panel.notifyTaskTerminal(batchId, entry);
      if (!task) return;
      const route = entry && entry.action === "compare" ? "compare" : "card";
      const fallback = { paperId: entry && entry.paperIds ? entry.paperIds[0] : null };
      const ref = resultRefFromTask(route, task, fallback);
      if (ref) openResult(ref);
    },
  });

  // --- 初始挂载 ---
  renderTabs(currentTabRef);
  await mountMain(currentTabRef);
  applyPanelPrefs();

  return () => {
    tabToken += 1;
    viewLoader.cancel();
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
    window.removeEventListener("resize", onFloatResize);
    if (sourceView) sourceView.destroy();
    if (typeof panel.destroy === "function") {
      panel.destroy();
    }
  };
}
