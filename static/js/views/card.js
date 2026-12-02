import { el } from "../dom.js";
import { get, post, pollTask, fillTranslations } from "../api.js";
import { bus } from "../context.js";
import { citationDetails, citationList } from "../components/citation.js";
import {
  computeSourceHash,
  detectSourceLang,
  langBadge,
  summaryNotice,
  translationBlock,
  translationNotice,
  translationOf,
} from "../components/bilingual.js";
import { confirmDialog } from "../components/confirm.js";
import { emptyState, errorState } from "../components/empty.js";
import { toastError, toastSuccess } from "../components/toast.js";
import { displayOrUnknown, fmtTime } from "../fmt.js";

const SECTION_ORDER = ["research_question", "method", "data", "conclusion", "limitation"];
const SECTION_LABELS = {
  research_question: "研究问题",
  method: "方法",
  data: "数据",
  conclusion: "主要结论",
  limitation: "局限",
};

function cardSlotId(paperId, sectionName, index) {
  return "card:" + paperId + ":" + sectionName + ":" + index;
}

function sectionHasTranslation(items) {
  return (items || []).some((item) => translationOf(item).status !== "absent");
}

function renderCardItem(item, paperId, sectionName, index, batchId) {
  const slotId = cardSlotId(paperId, sectionName, index);
  let node = null;

  const request = async (button) => {
    button.disabled = true;
    try {
      const sourceText = String(item.text || "");
      const hash = await computeSourceHash(sourceText);
      const data = await fillTranslations(batchId, [
        { slot_id: slotId, text_hash: hash, source_text: sourceText },
      ]);
      const hit = (data.results || {})[slotId] || { status: "failed" };
      item.translation = {
        status: hit.status,
        text: hit.status === "ok" ? hit.text : null,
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
    const translation = translationOf(item);
    const next = translationBlock({
      original: item.text || "",
      status: translation.status,
      text: translation.text,
      chars: translation.chars,
      truncated: Boolean(translation.truncated),
      srcLang: detectSourceLang(item.text),
      dstLang: "zh",
      collapsible: true,
      defaultOpen: true,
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

function sectionBadge() {
  return el("span", { class: "card-section-langs" }, [
    langBadge("en"),
    el("span", { class: "bilingual-arrow", text: "→" }),
    langBadge("zh"),
  ]);
}

function renderCard(card, batchId) {
  const header = card.header || {};
  const sections = (card.sections || [])
    .slice()
    .sort((a, b) => SECTION_ORDER.indexOf(a.name) - SECTION_ORDER.indexOf(b.name));

  const head = el("div", { class: "panel" }, [
    el("div", { class: "panel-head" }, [
      el("h2", { class: "grow", text: (header.paper_id || "") + " · " + displayOrUnknown(header.title) }),
      el("span", { class: "badge", text: "版本 " + (card.version || 1) }),
      card.status === "invalidated"
        ? el("span", { class: "badge badge-invalidated", text: "已失效" })
        : el("span", { class: "badge badge-readable", text: "有效" }),
    ]),
    el("div", { class: "panel-body" }, [
      el("dl", { class: "kv" }, [
        el("dt", { text: "论文" }),
        el("dd", { class: "mono", text: header.paper_id || "" }),
        el("dt", { text: "标题" }),
        el("dd", { text: displayOrUnknown(header.title) }),
        el("dt", { text: "作者" }),
        el("dd", { text: displayOrUnknown(header.authors) }),
        el("dt", { text: "年份" }),
        el("dd", { text: displayOrUnknown(header.year) }),
        el("dt", { text: "出版物" }),
        el("dd", { text: displayOrUnknown(header.venue) }),
        el("dt", { text: "生成时间" }),
        el("dd", { text: fmtTime(card.generated_at) }),
      ]),
    ]),
  ]);

  const body = el("div", { class: "panel" });
  sections.forEach((section) => {
    const items = section.items || [];
    const title = el("h3", { text: SECTION_LABELS[section.name] || section.name });
    const block = el("div", { class: "card-section" }, [
      sectionHasTranslation(items)
        ? el("div", { class: "card-section-head" }, [title, sectionBadge()])
        : title,
    ]);
    items.forEach((item, index) => {
      if (item.kind === "missing") {
        block.appendChild(el("div", { class: "card-missing", text: item.text || "论文未明确说明" }));
        return;
      }
      block.appendChild(
        el("div", { class: "card-item" }, [
          el("div", { class: "grow stack" }, [
            renderCardItem(item, header.paper_id || "", section.name, index, batchId),
            citationList(item.citations, batchId),
            citationDetails(item.citations, batchId),
          ]),
        ])
      );
    });
    body.appendChild(block);
  });

  return el("div", { class: "stack" }, [summaryNotice(card.translation_summary), head, body]);
}

export async function mount(container) {
  const batchId = bus.getBatchId();
  const page = el("section", { class: "stack" });
  const noticeSlot = el("div", { class: "notice-slot" });
  container.replaceChildren(page);
  page.appendChild(noticeSlot);
  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "速读卡" }),
        el("p", {
          class: "page-sub",
          text: "固定五栏目：研究问题 / 方法 / 数据 / 主要结论 / 局限；每条要点均可回查原文。",
        }),
      ]),
    ])
  );

  get("/api/v1/capabilities")
    .then((capability) => {
      const banner = translationNotice(capability);
      if (banner) noticeSlot.replaceChildren(banner);
    })
    .catch(() => {});

  if (!batchId) {
    page.appendChild(
      emptyState({
        title: "尚未选择批次",
        text: "请先创建或打开一个批次。",
        actionLabel: "前往批次",
        onAction: () => bus.navigate("batches"),
      })
    );
    return null;
  }

  let batch;
  try {
    batch = await get("/api/v1/batches/" + encodeURIComponent(batchId));
  } catch (error) {
    page.appendChild(errorState(error, { onRetry: () => bus.navigate("card") }));
    return null;
  }
  const readable = (batch.papers || []).filter((paper) => paper.status === "readable");
  if (!readable.length) {
    page.appendChild(
      emptyState({
        title: "暂无可生成速读卡的论文",
        text: "请先上传论文并等待解析完成。",
        actionLabel: "查看总览",
        onAction: () => bus.navigate("overview"),
      })
    );
    return null;
  }

  const select = el(
    "select",
    { class: "select", "aria-label": "选择论文" },
    readable.map((paper) =>
      el("option", { value: paper.paper_id, text: paper.paper_id + " · " + (paper.title || "") })
    )
  );
  const generateBtn = el("button", { class: "btn btn-primary", type: "button", text: "生成速读卡" });
  const exportLink = el("a", { class: "btn", href: "#", download: "", text: "导出 Markdown" });
  exportLink.classList.add("hidden");
  const status = el("div", { class: "small muted" });
  const view = el("div", { class: "stack" });

  let currentCard = null;

  const loadCard = async (paperId) => {
    view.replaceChildren(el("p", { class: "loading", text: "加载中…" }));
    exportLink.classList.add("hidden");
    currentCard = null;
    try {
      const card = await get(
        "/api/v1/batches/" +
          encodeURIComponent(batchId) +
          "/papers/" +
          encodeURIComponent(paperId) +
          "/card"
      );
      currentCard = card;
      generateBtn.textContent = "重新生成";
      exportLink.href =
        "/api/v1/batches/" +
        encodeURIComponent(batchId) +
        "/papers/" +
        encodeURIComponent(paperId) +
        "/card/export";
      exportLink.classList.remove("hidden");
      view.replaceChildren(renderCard(card, batchId));
    } catch (error) {
      if (error.code === "E_NOT_FOUND") {
        generateBtn.textContent = "生成速读卡";
        view.replaceChildren(
          emptyState({
            title: "该论文尚无有效速读卡",
            text: "点击「生成速读卡」按固定五栏目整理要点，生成过程不会改写正文。",
          })
        );
        return;
      }
      view.replaceChildren(errorState(error, { onRetry: () => loadCard(paperId) }));
    }
  };

  const generateViaAgent = async (paperId, force) => {
    // 结构化意图经统一编排入口（与自然语言同流程），停用或失败时回退直连
    const data = await post("/api/v1/agent", {
      batch_id: batchId,
      text: "",
      action: "speed_read",
      paper_ids: [paperId],
      force_regenerate: Boolean(force),
      trigger_source: "button",
    });
    if (!data.task_id || data.status === "failed" || data.status === "rejected") {
      throw new Error(
        (data.error && data.error.message) ||
          (data.rejection && data.rejection.message) ||
          "编排未返回任务"
      );
    }
    return data.task_id;
  };

  const generateDirect = async (paperId, force) => {
    const data = await post(
      "/api/v1/batches/" +
        encodeURIComponent(batchId) +
        "/papers/" +
        encodeURIComponent(paperId) +
        "/card",
      { mode: "auto", force_regenerate: Boolean(force) }
    );
    return data.task_id;
  };

  const generate = async () => {
    const paperId = select.value;
    if (!paperId) return;
    if (currentCard) {
      const ok = await confirmDialog({
        title: "重新生成速读卡",
        message: "将生成新版本并把当前卡片标记为历史版本，是否继续？",
        confirmText: "重新生成",
      });
      if (!ok) return;
    }
    generateBtn.disabled = true;
    status.textContent = "正在生成…";
    const force = Boolean(currentCard);
    let taskId;
    try {
      taskId = await generateViaAgent(paperId, force);
    } catch (agentError) {
      try {
        taskId = await generateDirect(paperId, force);
      } catch (error) {
        status.textContent = "";
        toastError(error);
        generateBtn.disabled = false;
        return;
      }
    }
    try {
      const handle = pollTask(taskId, {
        onUpdate: (task) => {
          status.textContent = "生成中 · " + (task.progress && task.progress.stage ? task.progress.stage : "处理中");
        },
      });
      const task = await handle.promise;
      if (task.status === "failed") {
        throw new Error((task.error && task.error.message) || "生成失败");
      }
      status.textContent = "已生成";
      toastSuccess("速读卡已生成");
      await loadCard(paperId);
    } catch (error) {
      status.textContent = "";
      toastError(error);
    } finally {
      generateBtn.disabled = false;
    }
  };

  generateBtn.addEventListener("click", generate);
  select.addEventListener("change", () => loadCard(select.value));

  page.appendChild(
    el("div", { class: "panel" }, [
      el("div", { class: "panel-head" }, [el("h2", { text: "选择论文" })]),
      el("div", { class: "panel-body stack" }, [
        el("div", { class: "row" }, [select, generateBtn, exportLink, status]),
      ]),
    ])
  );
  page.appendChild(view);
  await loadCard(select.value);
  return null;
}