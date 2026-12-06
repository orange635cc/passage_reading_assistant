import { el } from "../dom.js";
import { get, fillTranslations, describeError } from "../api.js";
import { open as openSourceView, R16_SOURCE_SIDEBAR_ENABLED } from "../source_sidebar.js";
import { openDialog } from "./confirm.js";
import { toastError } from "./toast.js";
import { fillRichText } from "../math_render.js";
import {
  computeSourceHash,
  detectSourceLang,
  translationBlock,
} from "./bilingual.js";

function renderPassage(citation, data) {
  return [
    el("p", { class: "small muted", text: data.label }),
    el("p", {
      class: "wrap-any",
      style: { "white-space": "pre-wrap" },
      text: data.text,
    }),
    el("hr", { class: "divider" }),
    el("dl", { class: "kv" }, [
      el("dt", { text: "论文" }),
      el("dd", { class: "mono", text: data.paper_id }),
      el("dt", { text: "页码" }),
      el("dd", { text: String(data.page) }),
      el("dt", { text: "段落" }),
      el("dd", { text: String(data.para) + " / 共 " + data.page_para_count + " 段" }),
      el("dt", { text: "印刷页码" }),
      el("dd", { text: data.printed_page_label || "未识别" }),
    ]),
  ];
}

export function openPassage(citation, batchId) {
  const body = el("div", { class: "stack" }, [el("p", { class: "loading", text: "正在读取原文…" })]);
  const closeBtn = el("button", { class: "btn", type: "button", text: "关闭" });
  const retryBtn = el("button", { class: "btn btn-primary", type: "button", text: "重试" });
  retryBtn.classList.add("hidden");
  const dialog = openDialog("原文回查 · " + citation.label, body, [retryBtn, closeBtn]);
  closeBtn.addEventListener("click", () => dialog.close());

  const params = new URLSearchParams({
    batch: batchId || "",
    paper: citation.paper_id,
    page: String(citation.page),
    para: String(citation.para),
  });

  const load = async () => {
    body.replaceChildren(el("p", { class: "loading", text: "正在读取原文…" }));
    retryBtn.classList.add("hidden");
    try {
      const data = await get("/api/v1/passage?" + params.toString());
      body.replaceChildren(...renderPassage(citation, data));
    } catch (error) {
      retryBtn.classList.remove("hidden");
      body.replaceChildren(
        el("div", { class: "error-box stack" }, [
          el("div", { class: "error-code", text: error.code || "E_SERVICE_DOWN" }),
          el("div", { text: describeError(error) }),
        ])
      );
    }
  };
  retryBtn.addEventListener("click", load);
  load();
  return dialog;
}

function sourceAnchor(citation) {
  if (!citation) return null;
  if (!citation.paper_id) return null;
  if (!Number.isInteger(citation.page) || citation.page < 1) return null;
  if (typeof citation.quote !== "string" || !citation.quote.trim()) return null;
  return {
    paper_id: citation.paper_id,
    page: citation.page,
    para: Number.isInteger(citation.para) ? citation.para : null,
    quote: citation.quote,
  };
}

// r16 2.5：结果语句「查看原文」入口；无完整锚点时不渲染（不伪装可定位）。
export function sourceEntry(citation, batchId) {
  if (!R16_SOURCE_SIDEBAR_ENABLED) return null;
  const anchor = sourceAnchor(citation);
  if (!anchor) return null;
  const label =
    citation.label || citation.paper_id + " · 第 " + citation.page + " 页";
  const button = el("button", {
    type: "button",
    class: "source-entry",
    "aria-label": "查看原文 " + label,
    "aria-expanded": "false",
    dataset: { anchor: JSON.stringify(anchor) },
    text: "查看原文",
  });
  button.addEventListener("click", () => {
    button.setAttribute("aria-expanded", "true");
    openSourceView({
      batchId: batchId,
      paper_id: anchor.paper_id,
      page: anchor.page,
      para: anchor.para,
      quote: anchor.quote,
      label: label,
      targets: [anchor],
      trigger: button,
    });
  });
  return button;
}

const citationNumbers = new Map();
let activePreview = null;

export function citationBadge(citation, batchId) {
  const label = citation.label || citation.paper_id + " · 第 " + citation.page + " 页";
  const key = [batchId, citation.paper_id, citation.page, citation.para].join(":");
  if (!citationNumbers.has(key)) citationNumbers.set(key, citationNumbers.size + 1);
  const number = citationNumbers.get(key);
  const button = el(
    "button",
    {
      type: "button",
      class: "citation citation-pill",
      "aria-label": "引用 " + number + "，" + label,
      "aria-haspopup": "dialog",
      "aria-expanded": "false",
    },
    String(number)
  );
  const group = el("span", { class: "citation-group" });
  group.appendChild(button);
  const preview = el("div", { class: "citation-preview", popover: "auto", role: "dialog", "aria-label": "引用来源预览" }, [
    el("div", { class: "citation-preview-label", text: citation.paper_id + " · 第 " + citation.page + " 页" }),
    el("div", { class: "citation-preview-title", text: citation.title || label }),
    el("blockquote", { class: "citation-preview-quote", text: citation.quote || "点击阅读原文，查看这条回答的依据。" }),
  ]);
  const entry = sourceEntry(citation, batchId);
  if (entry) {
    entry.textContent = "在 PDF 中阅读 ↗";
    entry.addEventListener("click", () => preview.hidePopover());
    preview.appendChild(entry);
  } else {
    preview.appendChild(el("button", { class: "btn btn-sm", text: "阅读原文", onClick: () => {
      preview.hidePopover(); openPassage(citation, batchId);
    } }));
  }
  group.appendChild(preview);
  let hideTimer = null;
  const cancelHide = () => window.clearTimeout(hideTimer);
  const show = () => {
    cancelHide();
    if (activePreview && activePreview !== preview && activePreview.isConnected && activePreview.matches(":popover-open")) activePreview.hidePopover();
    if (!preview.matches(":popover-open")) preview.showPopover();
    activePreview = preview;
    const rect = button.getBoundingClientRect();
    const size = preview.getBoundingClientRect();
    preview.style.left = Math.max(12, Math.min(rect.left, window.innerWidth - size.width - 12)) + "px";
    preview.style.top = Math.max(8, rect.bottom + size.height + 12 < window.innerHeight ? rect.bottom + 8 : rect.top - size.height - 8) + "px";
    button.setAttribute("aria-expanded", "true");
  };
  const hideLater = () => { hideTimer = window.setTimeout(() => {
    if (preview.isConnected && preview.matches(":popover-open")) preview.hidePopover();
  }, 220); };
  button.addEventListener("click", show);
  button.addEventListener("pointerenter", show);
  button.addEventListener("pointerleave", hideLater);
  preview.addEventListener("pointerenter", cancelHide);
  preview.addEventListener("pointerleave", hideLater);
  preview.addEventListener("toggle", () => {
    button.setAttribute("aria-expanded", String(preview.matches(":popover-open")));
  });
  return group;
}

export function citedParagraph(text, citations, batchId) {
  const prose = el("span", { class: "reading-prose-text" });
  fillRichText(prose, text || "");
  return el("p", { class: "reading-prose" }, [prose, citationList(citations, batchId)]);
}

export function citationList(citations, batchId) {
  const list = el("span", { class: "citation-list" });
  const seen = new Set();
  (citations || []).forEach((citation) => {
    const key = [citation.paper_id, citation.page, citation.para].join(":");
    if (seen.has(key)) return;
    seen.add(key);
    try {
      list.appendChild(citationBadge(citation, batchId));
    } catch (error) {
      toastError(error);
    }
  });
  return list;
}
function citationSlotId(citation) {
  return (
    "citation:" +
    String(citation.paper_id || "") +
    "-" +
    String(citation.page || "") +
    "-" +
    String(citation.para || "")
  );
}

function renderCitationTranslation(citation, batchId) {
  const label = citation.label || citation.paper_id + " · 第 " + citation.page + " 页";
  const quote = String(citation.quote || "");
  const copyText = quote ? quote + "\n" + label : label;
  let node = null;

  const request = async (button) => {
    if (!batchId) {
      toastError({ message: "缺少批次信息，无法补译" });
      return;
    }
    button.disabled = true;
    try {
      const slotId = citationSlotId(citation);
      const hash = await computeSourceHash(quote);
      const data = await fillTranslations(batchId, [
        { slot_id: slotId, text_hash: hash, source_text: quote },
      ]);
      const hit = (data.results || {})[slotId] || { status: "failed" };
      citation.translation_status = hit.status;
      citation.quote_translation = hit.status === "ok" ? hit.text : null;
      citation.translation_meta = {
        chars: Number(hit.chars || 0),
        engine: hit.engine || null,
        truncated: Boolean(hit.truncated),
      };
      if (node && node.parentNode) {
        build();
      }
    } catch (error) {
      button.disabled = false;
      toastError(error);
    }
  };

  const build = () => {
    const meta = citation.translation_meta || {};
    const next = translationBlock({
      original: quote,
      status: citation.translation_status || "absent",
      text: citation.quote_translation,
      chars: meta.chars,
      truncated: Boolean(meta.truncated),
      srcLang: detectSourceLang(quote),
      dstLang: citation.translation_lang || "zh",
      collapsible: true,
      defaultOpen: false,
      copyText: copyText,
      onGenerate: (button) => request(button),
      onRetry: (button) => request(button),
    });
    if (node && node.parentNode) {
      node.replaceWith(next);
    }
    node = next;
    return next;
  };

  return build();
}

export function citationDetails(citations, batchId) {
  const items = (citations || []).filter((citation) => {
    if (!citation) return false;
    const status = citation.translation_status;
    return Boolean(status) && status !== "absent" && status !== "skipped";
  });
  if (!items.length) return null;
  const container = el("div", { class: "citation-details stack" });
  items.forEach((citation) => {
    container.appendChild(renderCitationTranslation(citation, batchId));
  });
  return container;
}
