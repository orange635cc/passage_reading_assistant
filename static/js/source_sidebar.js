// r16 2.3/3.2 左栏容器、焦点、三形态与选区引用入口（AP-23 / AP-25 / AR-79）。
// 不写 localStorage/sessionStorage、不入 batch_state；会话内状态仅存模块级 Map。
import { el } from "./dom.js";
import { describeError } from "./api.js";
import * as sourcePdf from "./source_pdf.js";
import { buildSelectionQuote } from "./selection_quote.js";
import { canUseVision, run as runVision, R16_VISION_PARSE_ENABLED } from "./vision_parse.js";
import { fillRichText } from "./math_render.js";

export const R16_SOURCE_SIDEBAR_ENABLED = true;

const MIN_SELECTION_CHARS = 1;

// 模块级会话状态：batchId -> {paperId,page,para,quote,scale,open,totalPages}
const viewStates = new Map();
let active = null;

function stateFor(batchId) {
  const key = String(batchId || "");
  if (!viewStates.has(key)) {
    viewStates.set(key, {
      paperId: null,
      page: 1,
      para: null,
      quote: "",
      label: "",
      scale: 1,
      fitWidth: true,
      open: false,
      totalPages: 0,
    });
  }
  return viewStates.get(key);
}

function sourceUrl(batchId, paperId) {
  return (
    "/api/v1/batches/" +
    encodeURIComponent(batchId) +
    "/papers/" +
    encodeURIComponent(paperId) +
    "/source"
  );
}

function normalizeTarget(target, batchId) {
  const source = target || {};
  const paperId = source.paper_id || source.paperId || null;
  const page = Number.isInteger(source.page) ? source.page : null;
  return {
    batchId: batchId || source.batchId || null,
    paperId: paperId,
    page: page,
    para: Number.isInteger(source.para) ? source.para : null,
    quote: typeof source.quote === "string" ? source.quote : "",
    label: typeof source.label === "string" ? source.label : "",
    targets: Array.isArray(source.targets) ? source.targets : null,
    trigger: source.trigger || null,
  };
}

export function createSourceSidebar(options = {}) {
  if (active) active.destroy();
  const host = options.host;
  const batchId = options.batchId;
  if (!host || !batchId) throw new Error("source_sidebar 需要 host 与 batchId");
  const state = stateFor(batchId);

  const aside = el("aside", {
    class: "source-sidebar",
    id: "source-sidebar",
    role: "complementary",
    "aria-label": "PDF 原文",
    "aria-hidden": "true",
    tabindex: "-1",
  });
  const mask = el("div", { class: "source-mask", "aria-hidden": "true" });

  const title = el("div", { class: "source-title", "aria-live": "polite", text: "原文" });
  const pageInfo = el("span", { class: "source-page-info", text: "第 1 页" });
  const status = el("div", { class: "source-status", "aria-live": "polite" });
  const visionSlot = el("div", {
    class: "source-vision",
    role: "region",
    "aria-label": "视觉解析结果",
  });
  visionSlot.hidden = true;

  const closeBtn = el("button", {
    class: "btn btn-sm source-close",
    type: "button",
    "aria-label": "关闭原文左栏",
    text: "关闭",
  });
  const expandBtn = el("button", {
    class: "btn btn-sm", type: "button", text: "铺满窗口", "aria-pressed": "false",
    onClick: () => {
      const expanded = aside.classList.toggle("is-expanded");
      expandBtn.textContent = expanded ? "恢复大小" : "铺满窗口";
      expandBtn.setAttribute("aria-pressed", String(expanded));
      state.fitWidth = true;
      reloadKeepAnchor();
    },
  });
  const fitBtn = el("button", {
    class: "btn btn-sm", type: "button", text: "适合宽度",
    onClick: () => { state.fitWidth = true; reloadKeepAnchor(); },
  });
  const prevAnchorBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    "aria-label": "上一个锚点",
    text: "上一锚点",
  });
  const nextAnchorBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    "aria-label": "下一个锚点",
    text: "下一锚点",
  });
  const pagePrevBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    "aria-label": "上一页",
    text: "上一页",
  });
  const pageNextBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    "aria-label": "下一页",
    text: "下一页",
  });
  const zoomOutBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    "aria-label": "缩小页面",
    text: "−",
  });
  const zoomInBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    "aria-label": "放大页面",
    text: "+",
  });
  const visionBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    "aria-label": "对本页做视觉解析",
    text: "视觉解析",
  });

  const quoteBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    "aria-label": "引用所选原文",
    text: "引用选区",
  });
  const clipboardBtn = el("button", {
    class: "btn btn-sm",
    type: "button",
    "aria-label": "从剪贴板引用",
    text: "从剪贴板引用",
  });
  const toolbar = el(
    "div",
    { class: "source-selection-toolbar", role: "toolbar", "aria-label": "选区引用工具" },
    [quoteBtn, clipboardBtn]
  );

  const pageSlot = el("div", {
    class: "source-pages",
    tabindex: "0",
    "aria-label": "PDF 页面容器",
  });

  const selectionFab = el("button", {
    class: "btn btn-sm source-quote-fab",
    type: "button",
    "aria-label": "引用所选原文",
    text: "引用",
  });
  selectionFab.hidden = true;

  aside.appendChild(
    el("div", { class: "source-head" }, [title, pageInfo, fitBtn, expandBtn, closeBtn])
  );
  aside.appendChild(
    el("div", { class: "source-nav" }, [
      prevAnchorBtn,
      nextAnchorBtn,
      pagePrevBtn,
      pageNextBtn,
      zoomOutBtn,
      zoomInBtn,
      visionBtn,
    ])
  );
  aside.appendChild(toolbar);
  aside.appendChild(visionSlot);
  aside.appendChild(status);
  aside.appendChild(pageSlot);
  aside.appendChild(selectionFab);
  host.appendChild(aside);
  host.appendChild(mask);

  let trigger = null;
  let currentHandle = null;
  let currentAnchor = null;
  let targetList = [];
  let targetIndex = 0;
  let selectionTimer = null;
  let destroyed = false;
  let loadVersion = 0;

  const persist = () => {
    state.open = aside.classList.contains("is-open");
    state.page = currentHandle ? currentHandle.pageNo : state.page;
    state.scale = currentHandle ? currentHandle.scale : state.scale;
  };

  const setStatus = (message, isError) => {
    status.textContent = message || "";
    status.classList.toggle("is-error", Boolean(isError));
  };

  const hideFab = () => {
    selectionFab.hidden = true;
  };

  const setSelectionEnabled = (enabled) => {
    quoteBtn.disabled = !enabled;
    clipboardBtn.disabled = !enabled;
    selectionFab.dataset.disabled = enabled ? "false" : "true";
    if (!enabled) hideFab();
  };

  const updateNavState = () => {
    const total = currentHandle ? currentHandle.numPages : 0;
    const page = currentHandle ? currentHandle.pageNo : state.page;
    pageInfo.textContent = total ? "第 " + page + " / " + total + " 页" : "第 " + page + " 页";
    pagePrevBtn.disabled = !total || page <= 1;
    pageNextBtn.disabled = !total || page >= total;
    prevAnchorBtn.disabled = targetList.length < 2;
    nextAnchorBtn.disabled = targetList.length < 2;
  };

  const renderError = (error, retry) => {
    const message = describeError(error);
    const box = el("div", { class: "source-error stack" }, [
      el("div", { class: "source-status is-error", text: "加载失败：" + message }),
      el("div", { class: "row" }, [
        el("button", { class: "btn btn-sm", type: "button", text: "重试", onClick: retry }),
        el("a", {
          class: "btn btn-sm",
          href: sourceUrl(batchId, state.paperId || ""),
          download: "",
          text: "下载原文",
        }),
      ]),
    ]);
    pageSlot.replaceChildren(box);
    setStatus("加载失败", true);
  };

  const renderMissingSource = (retry) => {
    const box = el("div", { class: "source-notice stack" }, [
      el("div", { class: "source-status", text: "未保存原文" }),
      el("div", {
        class: "small muted",
        text: "该论文未保存原文（历史批次），重新导入该 PDF 后可回看",
      }),
      el("div", { class: "row" }, [
        el("button", { class: "btn btn-sm", type: "button", text: "重试", onClick: retry }),
      ]),
    ]);
    pageSlot.replaceChildren(box);
    setStatus("未保存原文");
  };

  const applyAnchor = (anchor) => {
    currentAnchor = anchor;
    state.paperId = anchor.paperId || state.paperId;
    state.para = anchor.para;
    state.quote = anchor.quote || "";
    state.label = anchor.label || "";
    if (Number.isInteger(anchor.page)) state.page = anchor.page;
    title.textContent = state.label || state.paperId || "原文";
  };

  const loadPage = async (anchor) => {
    const version = ++loadVersion;
    applyAnchor(anchor);
    if (!state.paperId) {
      pageSlot.replaceChildren(
        el("div", { class: "source-notice stack" }, [
          el("div", {
            class: "small muted",
            text: "暂无可定位的原文信息，请从结果中的「查看原文」进入",
          }),
        ])
      );
      setStatus("暂无可定位的原文信息");
      return;
    }
    setStatus("加载中…");
    pageSlot.replaceChildren(el("div", { class: "source-status", text: "正在读取原文…" }));
    try {
      const url = sourceUrl(batchId, state.paperId);
      const doc = await sourcePdf.ensureDocument(url);
      if (destroyed || version !== loadVersion) return;
      state.totalPages = doc.numPages;
      const wanted = Number.isInteger(anchor.page) ? anchor.page : state.page;
      const pageNo = sourcePdf.clampPage(wanted, doc.numPages);
      if (state.fitWidth && pageSlot.clientWidth > 0) {
        const page = await doc.getPage(pageNo);
        if (destroyed || version !== loadVersion) return;
        state.scale = sourcePdf.clampScale((pageSlot.clientWidth - 24) / page.getViewport({ scale: 1 }).width);
      }
      const handle = await sourcePdf.renderPage(pageSlot, pageNo, { scale: state.scale });
      if (destroyed || version !== loadVersion) return;
      currentHandle = handle;
      state.page = pageNo;
      updateNavState();
      persist();
      const outOfRange = Number.isInteger(anchor.page) && (anchor.page < 1 || anchor.page > doc.numPages);
      if (!handle.hasText) {
        setSelectionEnabled(false);
        setStatus("该页不支持文本选取");
      } else {
        setSelectionEnabled(true);
        if (anchor.quote) {
          const located = sourcePdf.locateQuote(handle, anchor.quote);
          if (located && located.itemIndexes.length) {
            sourcePdf.paintHighlight(handle, located.itemIndexes);
            setStatus("已定位原句");
          } else {
            sourcePdf.clearHighlight(handle);
            setStatus("无法精确定位原句，已定位到第 " + pageNo + " 页");
          }
        } else if (outOfRange) {
          setStatus("无法定位原句，已定位到第 " + pageNo + " 页");
        } else {
          setStatus("");
        }
      }
      if (!anchor.quote || !handle.textLayer.querySelector(".is-anchor")) {
        handle.wrap.scrollIntoView({ block: "start" });
      }
      closeBtn.focus();
    } catch (error) {
      if (destroyed || version !== loadVersion) return;
      currentHandle = null;
      setSelectionEnabled(false);
      if (error && error.code === "E_NOT_FOUND") {
        renderMissingSource(() => loadPage(anchor));
      } else {
        renderError(error, () => loadPage(anchor));
      }
    }
  };

  const open = async (target) => {
    if (!R16_SOURCE_SIDEBAR_ENABLED) return;
    const wanted = normalizeTarget(target, batchId);
    if (!wanted.batchId || !wanted.paperId) {
      setStatus("该语句无原文定位", true);
      return;
    }
    trigger = wanted.trigger || document.activeElement;
    if (typeof options.onWillOpen === "function") options.onWillOpen();
    aside.classList.add("is-open");
    mask.classList.add("is-open");
    host.classList.add("is-source-open");
    aside.setAttribute("aria-hidden", "false");
    if (typeof options.onOpen === "function") options.onOpen(wanted);
    setStatus("加载中…");
    refreshVisionAvailability();
    targetList = wanted.targets || [];
    targetIndex = 0;
    const anchor = {
      paperId: wanted.paperId,
      page: Number.isInteger(wanted.page) ? wanted.page : state.page,
      para: wanted.para,
      quote: wanted.quote,
      label: wanted.label,
    };
    await loadPage(anchor);
  };

  const close = (opts = {}) => {
    loadVersion += 1;
    const restore = opts.restoreFocus !== false;
    aside.classList.remove("is-open");
    mask.classList.remove("is-open");
    host.classList.remove("is-source-open");
    aside.setAttribute("aria-hidden", "true");
    hideFab();
    if (visionAbort) {
      visionAbort.abort();
      visionAbort = null;
    }
    visionSlot.hidden = true;
    if (currentHandle) sourcePdf.clearHighlight(currentHandle);
    persist();
    if (typeof options.onClose === "function") options.onClose();
    if (restore && trigger && typeof trigger.focus === "function") trigger.focus();
  };

  const isOpen = () => aside.classList.contains("is-open");

  const shiftAnchor = (delta) => {
    if (targetList.length < 2) return;
    targetIndex = (targetIndex + delta + targetList.length) % targetList.length;
    const next = targetList[targetIndex];
    loadPage({
      paperId: next.paper_id || next.paperId || state.paperId,
      page: next.page,
      para: next.para,
      quote: next.quote,
      label: next.label,
    });
  };

  const reloadKeepAnchor = () => {
    loadPage(currentAnchor || {
      paperId: state.paperId,
      page: state.page,
      para: state.para,
      quote: state.quote,
      label: state.label,
    });
  };

  const goPage = (delta) => {
    if (!currentHandle) return;
    const next = sourcePdf.clampPage(currentHandle.pageNo + delta, currentHandle.numPages);
    if (next === currentHandle.pageNo) return;
    loadPage({ paperId: state.paperId, page: next, para: null, quote: "", label: state.label });
  };

  const zoom = (delta) => {
    state.fitWidth = false;
    state.scale = sourcePdf.clampScale(state.scale + delta);
    reloadKeepAnchor();
  };

  const quoteFromText = (raw) => {
    const value = String(raw == null ? "" : raw);
    if (value.trim().length < MIN_SELECTION_CHARS) {
      setStatus("请先选择要引用的原文", true);
      return;
    }
    const quote = buildSelectionQuote({
      paperId: state.paperId,
      page: currentHandle ? currentHandle.pageNo : state.page,
      para: null,
      text: value,
      label: state.paperId + " · 第 " + (currentHandle ? currentHandle.pageNo : state.page) + " 页",
    });
    if (!quote) {
      setStatus("所选内容无法引用", true);
      return;
    }
    hideFab();
    if (typeof options.onQuote === "function") options.onQuote(quote);
    setStatus("已加入引用，输入问题后发送");
  };

  const quoteSelection = () => {
    const selection = typeof window.getSelection === "function" ? window.getSelection() : null;
    quoteFromText(selection ? selection.toString() : "");
  };

  const quoteClipboard = async () => {
    let text = "";
    try {
      if (navigator.clipboard && typeof navigator.clipboard.readText === "function") {
        text = await navigator.clipboard.readText();
      }
    } catch (error) {
      text = "";
    }
    if (!text) {
      text = typeof window.prompt === "function" ? window.prompt("粘贴要引用的原文") || "" : "";
    }
    quoteFromText(text);
  };

  const updateSelectionFab = () => {
    if (!isOpen() || selectionFab.dataset.disabled === "true") {
      hideFab();
      return;
    }
    const selection = typeof window.getSelection === "function" ? window.getSelection() : null;
    if (!selection || selection.isCollapsed || !selection.rangeCount) {
      hideFab();
      return;
    }
    const range = selection.getRangeAt(0);
    if (!pageSlot.contains(range.commonAncestorContainer)) {
      hideFab();
      return;
    }
    const text = selection.toString();
    if (text.trim().length < MIN_SELECTION_CHARS) {
      hideFab();
      return;
    }
    const rect = range.getBoundingClientRect();
    const hostRect = aside.getBoundingClientRect();
    if (!rect.width && !rect.height) {
      hideFab();
      return;
    }
    selectionFab.hidden = false;
    selectionFab.style.left = Math.max(8, rect.left - hostRect.left) + "px";
    selectionFab.style.top = Math.max(8, rect.top - hostRect.top - 36) + "px";
  };

  const onSelectionChange = () => {
    if (selectionTimer) window.clearTimeout(selectionTimer);
    selectionTimer = window.setTimeout(updateSelectionFab, 150);
  };
  document.addEventListener("selectionchange", onSelectionChange);

  closeBtn.addEventListener("click", () => close({ restoreFocus: true }));
  mask.addEventListener("click", () => close({ restoreFocus: true }));
  aside.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      close({ restoreFocus: true });
    }
  });
  prevAnchorBtn.addEventListener("click", () => shiftAnchor(-1));
  nextAnchorBtn.addEventListener("click", () => shiftAnchor(1));
  pagePrevBtn.addEventListener("click", () => goPage(-1));
  pageNextBtn.addEventListener("click", () => goPage(1));
  zoomOutBtn.addEventListener("click", () => zoom(-0.25));
  zoomInBtn.addEventListener("click", () => zoom(0.25));
  quoteBtn.addEventListener("click", quoteSelection);
  clipboardBtn.addEventListener("click", quoteClipboard);
  selectionFab.addEventListener("click", quoteSelection);
  const VISION_REASON_TEXT = {
    vision_offline: "离线：视觉解析不可用",
    vision_not_configured: "未配置模型：视觉解析不可用",
    vision_untested: "模型未测通：视觉解析不可用",
    vision_disabled: "视觉解析已停用",
    vision_unsupported: "当前模型不支持图像输入，已降级",
    vision_timeout: "视觉解析超时，已降级",
    vision_upstream: "视觉解析失败，可改用文本抽取",
    vision_too_large: "页面图像超出外发限额，可改用文本抽取",
    vision_unavailable: "视觉解析不可用",
  };

  const showVisionResult = (result) => {
    visionSlot.replaceChildren();
    visionSlot.hidden = false;
    if (result && result.status === "ok") {
      visionSlot.appendChild(
        el("div", {
          class: "small muted",
          text: "由模型视觉解析生成 · 第 " + (result.page || state.page) + " 页",
        })
      );
      const body = el("div", { class: "source-vision-text wrap-any" });
      fillRichText(body, result.text || "");
      visionSlot.appendChild(body);
      return;
    }
    const reason =
      (result && (VISION_REASON_TEXT[result.degraded_reason] || result.message)) ||
      "视觉解析不可用";
    visionSlot.appendChild(el("div", { class: "small muted", text: reason }));
    const fallback = el("button", {
      class: "btn btn-sm",
      type: "button",
      text: "改用文本抽取",
    });
    fallback.addEventListener("click", () => {
      visionSlot.hidden = true;
      setStatus("已使用原文文本层");
    });
    visionSlot.appendChild(fallback);
  };

  const showVisionRunning = (controller) => {
    visionSlot.replaceChildren();
    visionSlot.hidden = false;
    visionSlot.appendChild(el("div", { class: "small muted", text: "视觉解析中…" }));
    const cancel = el("button", { class: "btn btn-sm", type: "button", text: "取消" });
    cancel.addEventListener("click", () => controller.abort());
    visionSlot.appendChild(cancel);
  };

  let visionAbort = null;

  const refreshVisionAvailability = async () => {
    if (!R16_VISION_PARSE_ENABLED) {
      visionBtn.disabled = true;
      visionBtn.title = "视觉解析已停用";
      return;
    }
    visionBtn.disabled = true;
    const availability = await canUseVision();
    if (destroyed) return;
    visionBtn.disabled = !availability.ok;
    visionBtn.title = availability.ok ? "对本页做视觉解析" : availability.reason;
    if (!availability.ok && visionSlot.hidden) {
      visionSlot.replaceChildren(
        el("div", { class: "small muted", text: availability.reason })
      );
      visionSlot.hidden = false;
    }
  };

  visionBtn.addEventListener("click", async () => {
    if (!R16_VISION_PARSE_ENABLED) {
      setStatus("视觉解析已停用", true);
      return;
    }
    if (!currentHandle) {
      setStatus("请先加载页面", true);
      return;
    }
    const page = currentHandle.pageNo;
    if (visionAbort) visionAbort.abort();
    const controller = new AbortController();
    visionAbort = controller;
    visionBtn.disabled = true;
    showVisionRunning(controller);
    setStatus("视觉解析中…");
    try {
      const result = await runVision(
        {
          batchId: batchId,
          paperId: state.paperId,
          page: page,
          lang: "en",
          handle: currentHandle,
          signal: controller.signal,
        },
        page
      );
      if (controller.signal.aborted) {
        visionSlot.hidden = true;
        setStatus("已取消视觉解析");
        return;
      }
      showVisionResult(result);
      setStatus(
        result.status === "ok" ? "视觉解析完成" : "视觉解析已降级",
        result.status !== "ok"
      );
      if (typeof options.onVision === "function") {
        options.onVision({ batchId: batchId, paperId: state.paperId, page: page, result });
      }
    } catch (error) {
      showVisionResult({ status: "failed", degraded_reason: "vision_request_failed", page: page });
      setStatus("视觉解析失败，可改用文本抽取", true);
    } finally {
      if (visionAbort === controller) visionAbort = null;
      visionBtn.disabled = false;
      refreshVisionAvailability();
    }
  });

  const destroy = () => {
    loadVersion += 1;
    if (destroyed) return;
    destroyed = true;
    if (visionAbort) {
      visionAbort.abort();
      visionAbort = null;
    }
    document.removeEventListener("selectionchange", onSelectionChange);
    if (selectionTimer) window.clearTimeout(selectionTimer);
    aside.remove();
    mask.remove();
    host.classList.remove("is-source-open");
    if (active === controller) active = null;
  };

  const controller = { open, close, isOpen, destroy, aside, mask };
  active = controller;
  updateNavState();
  return controller;
}

export function open(target) {
  if (!active) return Promise.resolve();
  return active.open(target);
}

export function close(opts) {
  if (active) active.close(opts);
}

export function isOpen() {
  return active ? active.isOpen() : false;
}

export function destroySourceSidebar() {
  if (active) active.destroy();
}
