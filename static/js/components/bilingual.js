import { el } from "../dom.js";
import {
  fmtDegradedReason,
  fmtLangBadge,
  fmtLangDirection,
  fmtTranslationStatus,
} from "../fmt.js";
import { fillRichText } from "../math_render.js";

export const TRANSLATION_DISCLAIMER = "机器翻译 · 仅辅助理解 · 引用以原文为准";
export const OFFLINE_NOTICE = "离线模式：未生成译文（原文为准）";

const INLINE_STATUSES = ["absent", "skipped"];
const FAILED_STATUSES = ["failed", "timeout", "dropped"];
const ZERO_WIDTH_RE = /[\u200b\u200c\u200d\u2060\ufeff\u00ad]/g;
const SPACE_RE = /\s+/g;
const CJK_RE = /[\u4e00-\u9fff]/g;
const LATIN_RE = /[A-Za-z]/g;

let blockSeq = 0;

export function detectSourceLang(value) {
  const text = String(value === null || value === undefined ? "" : value);
  const cjk = (text.match(CJK_RE) || []).length;
  const latin = (text.match(LATIN_RE) || []).length;
  if (!cjk && !latin) return "undetermined";
  if (cjk >= latin * 2) return "zh";
  if (latin >= cjk * 2) return "en";
  return "mixed";
}

export function normalizeSource(value) {
  return String(value === null || value === undefined ? "" : value)
    .normalize("NFKC")
    .replace(ZERO_WIDTH_RE, "")
    .replace(SPACE_RE, " ")
    .trim();
}

export async function computeSourceHash(value) {
  if (!window.crypto || !window.crypto.subtle || typeof window.TextEncoder !== "function") {
    throw new Error("当前浏览器不支持本地哈希计算");
  }
  const bytes = new window.TextEncoder().encode(normalizeSource(value));
  const digest = await window.crypto.subtle.digest("SHA-256", bytes);
  const hex = Array.prototype.map
    .call(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0"))
    .join("");
  return "sha256:" + hex;
}

export function translationOf(item) {
  const value = item && item.translation;
  if (!value || typeof value !== "object") {
    return { status: "absent" };
  }
  return value;
}

export function langBadge(lang, extraClass) {
  return el("span", {
    class: "lang-badge" + (extraClass ? " " + extraClass : ""),
    title: fmtLangDirection(lang, "zh"),
    text: fmtLangBadge(lang),
  });
}

export function copyOriginalButton(value, label) {
  const baseLabel = label || "复制原文";
  const button = el("button", {
    class: "btn btn-sm btn-ghost copy-original",
    type: "button",
    text: baseLabel,
  });
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(String(value === null || value === undefined ? "" : value));
      button.textContent = "已复制原文";
    } catch (error) {
      button.textContent = "请手动复制原文";
    }
    window.setTimeout(() => {
      button.textContent = baseLabel;
    }, 2000);
  });
  return button;
}

function makeToggle(target, initialCollapsed) {
  const targetId = "bilingual-body-" + (blockSeq += 1);
  target.id = targetId;
  let collapsed = initialCollapsed;
  target.hidden = collapsed;
  const toggle = el("button", {
    class: "btn btn-sm bilingual-toggle",
    type: "button",
    "aria-controls": targetId,
    "aria-expanded": String(!collapsed),
    text: collapsed ? "查看中文译文" : "收起译文",
  });
  toggle.addEventListener("click", () => {
    collapsed = !collapsed;
    target.hidden = collapsed;
    toggle.textContent = collapsed ? "查看中文译文" : "收起译文";
    toggle.setAttribute("aria-expanded", String(!collapsed));
  });
  return toggle;
}

export function translationBlock(options) {
  const opts = options || {};
  const original =
    opts.original === null || opts.original === undefined
      ? String(opts.sourceText || "")
      : String(opts.original);
  const status = opts.status || "absent";
  if (INLINE_STATUSES.indexOf(status) !== -1) {
    const inline = el("span", { class: "wrap-any" });
    fillRichText(inline, original);
    return inline;
  }

  const srcLang = opts.srcLang || "en";
  const dstLang = opts.dstLang || "zh";
  const head = el("div", { class: "bilingual-head" }, [
    langBadge(srcLang, "lang-badge-src"),
    el("span", { class: "bilingual-arrow", text: "→" }),
    langBadge(dstLang, "lang-badge-dst"),
    el("span", {
      class: "bilingual-status" + (status === "ok" ? " is-ok" : " is-muted"),
      text: fmtTranslationStatus(status),
    }),
  ]);
  const target = el("div", { class: "bilingual-target", "aria-label": "译文" });
  const sourceText = el("span", { class: "wrap-any" });
  fillRichText(sourceText, original);
  const source = el("div", { class: "bilingual-source", "aria-label": "原文" }, [sourceText]);
  const children = [head, source];

  if (status === "ok") {
    const translationText = opts.text === null || opts.text === undefined ? "" : String(opts.text);
    const direction = el("div", { class: "bilingual-lang" }, [
      el("span", { text: fmtLangDirection(srcLang, dstLang) }),
      opts.truncated ? el("span", { class: "small muted", text: " · 译文已截断" }) : null,
    ]);
    target.appendChild(direction);
    target.appendChild(el("div", { class: "bilingual-text wrap-any", text: translationText }));
    if (opts.collapsible) {
      head.appendChild(makeToggle(target, opts.defaultOpen === false));
    }
    head.appendChild(
      copyOriginalButton(opts.copyText === undefined ? original : opts.copyText)
    );
    children.push(target);
  } else if (status === "pending" || status === "stale") {
    const generateBtn = el("button", {
      class: "btn btn-sm btn-primary",
      type: "button",
      text: status === "stale" ? "重新生成译文" : "生成译文",
    });
    generateBtn.addEventListener("click", () => {
      if (typeof opts.onGenerate === "function") {
        opts.onGenerate(generateBtn);
      }
    });
    head.appendChild(generateBtn);
    children.push(
      el("div", { class: "bilingual-skeleton", "aria-hidden": "true" }, [
        el("span", { class: "skeleton-bar" }),
        el("span", { class: "skeleton-bar is-short" }),
      ])
    );
  } else if (FAILED_STATUSES.indexOf(status) !== -1) {
    const retryBtn = el("button", {
      class: "btn btn-sm",
      type: "button",
      text: "重试",
    });
    retryBtn.addEventListener("click", () => {
      if (typeof opts.onRetry === "function") {
        opts.onRetry(retryBtn);
      }
    });
    head.appendChild(retryBtn);
  }

  children.push(el("div", { class: "bilingual-foot", text: TRANSLATION_DISCLAIMER }));
  return el("div", { class: "bilingual" }, children);
}

export function summaryNotice(summary) {
  if (!summary || !Number(summary.total)) return null;
  const total = Number(summary.total);
  const ok = Number(summary.ok || 0);
  const quota = Number(summary.quota_exceeded || 0);
  const failed = Number(summary.failed || 0) + Number(summary.timeout || 0);
  const pending = Number(summary.pending || 0);
  if (!ok && !quota && !failed && !pending) return null;
  const parts = ["已翻译 " + ok + "/" + total + " 条"];
  if (pending) parts.push(pending + " 条待生成");
  if (quota) parts.push(quota + " 条超出译文额度");
  if (failed) parts.push(failed + " 条生成失败");
  return el("div", { class: "translation-summary", role: "note" }, [
    el("span", { class: "badge badge-mode", text: "双语" }),
    el("span", { class: "small", text: parts.join("，") }),
    summary.degraded_reason
      ? el("span", { class: "small muted", text: fmtDegradedReason(summary.degraded_reason) })
      : null,
  ]);
}

export function translationNotice(capability) {
  const block = capability && capability.translation;
  if (!block || !block.enabled) return null;
  const reason = block.degraded_reason;
  if (reason !== "offline" && reason !== "model_unavailable") return null;
  return el("div", { class: "offline-banner", role: "status" }, [
    el("span", { class: "offline-banner-mark", "aria-hidden": "true" }),
    el("span", {
      class: "small",
      text: reason === "offline" ? OFFLINE_NOTICE : fmtDegradedReason(reason),
    }),
  ]);
}