import { el } from "../dom.js";
import { get, fillTranslations, describeError } from "../api.js";
import { openDialog } from "./confirm.js";
import { toastError } from "./toast.js";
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

export function citationBadge(citation, batchId) {
  const label = citation.label || citation.paper_id + " · 第 " + citation.page + " 页";
  const button = el(
    "button",
    {
      type: "button",
      class: "citation",
      title: citation.quote || "查看原文",
      "aria-label": "查看出处 " + label,
    },
    label
  );
  button.addEventListener("click", () => {
    openPassage(citation, batchId);
  });
  return button;
}

export function citationList(citations, batchId) {
  const list = el("span", { class: "citation-list" });
  (citations || []).forEach((citation) => {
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