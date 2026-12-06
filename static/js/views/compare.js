import { el } from "../dom.js";
import { get, post, pollTask, fillTranslations } from "../api.js";
import { bus } from "../context.js";
import { citationBadge, citedParagraph } from "../components/citation.js";
import { hasActiveTask, registerTask, updateTaskEntry } from "../task_registry.js";
import { bindChecks, getViewing } from "../batch_state.js";
import {
  computeSourceHash,
  detectSourceLang,
  summaryNotice,
  translationBlock,
  translationNotice,
  translationOf,
} from "../components/bilingual.js";
import { emptyState, errorState } from "../components/empty.js";
import { toastError, toastSuccess } from "../components/toast.js";
import { fmtTime } from "../fmt.js";
import { fillRichText } from "../math_render.js";

const DIMENSION_ORDER = ["method", "dataset", "metric", "conclusion"];
const DIMENSION_LABELS = {
  method: "方法",
  dataset: "数据集",
  metric: "指标",
  conclusion: "结论",
};

function fillOnDemand(owner, slotId, sourceText, batchId) {
  let node = null;

  const request = async (button) => {
    button.disabled = true;
    try {
      const hash = await computeSourceHash(sourceText);
      const data = await fillTranslations(batchId, [
        { slot_id: slotId, text_hash: hash, source_text: sourceText },
      ]);
      const hit = (data.results || {})[slotId] || { status: "failed" };
      owner.translation = {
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
    const translation = translationOf(owner);
    const next = translationBlock({
      original: sourceText,
      status: translation.status,
      text: translation.text,
      chars: translation.chars,
      truncated: Boolean(translation.truncated),
      srcLang: detectSourceLang(sourceText),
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

function renderTable(table, batchId) {
  const columns = table.columns || [];
  const thead = el("thead", {}, [
    el("tr", {}, [el("th", { text: "维度" })].concat(
      columns.map((column) =>
        el("th", {}, [
          el("div", { class: "mono", text: column.paper_id }),
          el("div", { class: "small muted", text: column.title_short || "" }),
        ])
      )
    )),
  ]);
  const rows = (table.rows || [])
    .slice()
    .sort((a, b) => DIMENSION_ORDER.indexOf(a.dimension) - DIMENSION_ORDER.indexOf(b.dimension));
  const tbody = el("tbody");
  rows.forEach((row) => {
    const cells = (table.cells || {})[row.dimension] || {};
    const tr = el("tr", {}, [
      el("th", { text: DIMENSION_LABELS[row.dimension] || row.label || row.dimension }),
    ]);
    columns.forEach((column) => {
      const cell = cells[column.paper_id] || {};
      const content = el("div", { class: "stack" });
      if (cell.state === "missing" || !cell.text) {
        content.appendChild(el("span", { class: "cell-missing", text: "论文未提及" }));
      } else if (table.mode === "model_reading") {
        content.appendChild(citedParagraph(cell.text, cell.citations, batchId));
      } else {
        content.appendChild(
          fillOnDemand(
            cell,
            "table:" + (table.table_id || "") + ":" + row.dimension + ":" + column.paper_id,
            String(cell.text),
            batchId
          )
        );
      }
      if (cell.note) {
        const noteEl = el("span", { class: "small muted" });
        fillRichText(noteEl, cell.note);
        content.appendChild(noteEl);
      }
      (table.mode === "model_reading" ? [] : cell.citations || []).forEach((citation) => {
        content.appendChild(citationBadge(citation, batchId));
      });
      tr.appendChild(el("td", {}, [content]));
    });
    tbody.appendChild(tr);
  });

  const caveats = el("div", { class: "stack" });
  (table.caveats || []).forEach((caveat, index) => {
    const text = String(caveat.text || "");
    let textNode;
    if (translationOf(caveat).status === "absent") {
      textNode = el("div", { class: "small wrap-any" });
      fillRichText(textNode, text);
    } else {
      textNode = fillOnDemand(
        caveat,
        "table:" + (table.table_id || "") + ":caveat:" + index,
        text,
        batchId
      );
    }
    caveats.appendChild(
      el("div", { class: "error-box", style: { "border-left-color": "var(--warn)" } }, [
        el("div", { class: "strong", text: "口径备注" }),
        textNode,
        el("div", {
          class: "small muted",
          text: "涉及论文：" + ((caveat.paper_ids || []).join("、") || "—"),
        }),
      ])
    );
  });

  return el("div", { class: "stack" }, [
    table.mode === "model_reading" && (table.summary || []).length
      ? el("article", { class: "panel panel-body" }, table.summary.map((point) => citedParagraph(point.text, point.citations, batchId))) : null,
    summaryNotice(table.translation_summary),
    el("div", { class: "table-wrap" }, [el("table", { class: "cmp-table" }, [thead, tbody])]),
    caveats,
    el("p", { class: "small muted", text: "生成时间：" + fmtTime(table.generated_at) }),
  ]);
}

export async function mount(container, ctx) {
  const batchId = ctx.batchId;
  const page = el("section", { class: "stack" });
  const noticeSlot = el("div", { class: "notice-slot" });
  container.replaceChildren(page);
  page.appendChild(noticeSlot);
  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "多篇对比" }),
        el("p", {
          class: "page-sub",
          text: "选择 2–5 篇已就绪论文，按方法 / 数据集 / 指标 / 结论四维度横向对比。",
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
        actionLabel: "返回首页",
        onAction: () => ctx.workspace.goHome(),
      })
    );
    return null;
  }

  let batch;
  try {
    batch = await get("/api/v1/batches/" + encodeURIComponent(batchId));
  } catch (error) {
    page.appendChild(errorState(error, { onRetry: () => ctx.workspace.switchTab("compare") }));
    return null;
  }
  const readable = (batch.papers || []).filter((paper) => paper.status === "readable");
  if (readable.length < 2) {
    page.appendChild(
      emptyState({
        title: "可对比论文不足 2 篇",
        text: "请先入库并解析完成至少 2 篇论文。",
        actionLabel: "去上传论文",
        onAction: () => ctx.workspace.switchTab("papers"),
      })
    );
    return null;
  }

  const checks = readable.map((paper) => {
    const box = el("input", { type: "checkbox", value: paper.paper_id });
    return {
      paper,
      box,
      node: el("label", { class: "check-item" }, [
        box,
        el("span", { class: "mono", text: paper.paper_id }),
        el("span", { text: paper.title || "" }),
      ]),
    };
  });
  const generateBtn = el("button", { class: "btn btn-primary", type: "button", text: "生成对比表" });
  const hint = el("span", { class: "small muted" });
  const exportLink = el("a", { class: "btn", href: "#", download: "", text: "导出 Markdown" });
  exportLink.classList.add("hidden");
  const view = el("div", { class: "stack" });

  const selected = () => checks.filter((item) => item.box.checked).map((item) => item.paper.paper_id);

  const updateState = () => {
    const ids = selected();
    if (ids.length < 2) {
      hint.textContent = "请至少选择 2 篇论文（当前 " + ids.length + " 篇）";
      generateBtn.disabled = true;
    } else if (ids.length > 5) {
      hint.textContent = "最多选择 5 篇论文";
      generateBtn.disabled = true;
    } else {
      hint.textContent = "已选择 " + ids.length + " 篇论文";
      generateBtn.disabled = false;
    }
  };
  checks.forEach((item) => item.box.addEventListener("change", updateState));

  // r11：批次级勾选状态（BS-01）+ 面板上下文上报（AP-05）
  const unbindChecks = bindChecks(
    batchId,
    "compare",
    checks.map((item) => item.box),
    readable.map((paper) => paper.paper_id)
  );
  const reportSelection = () => {
    if (ctx.workspace && ctx.workspace.reportSelections) {
      ctx.workspace.reportSelections({ compare: selected() });
    }
  };
  checks.forEach((item) => item.box.addEventListener("change", reportSelection));
  reportSelection();
  updateState();

  const showTable = (table) => {
    noticeSlot.replaceChildren();
    if (table.status === "invalidated") {
      view.replaceChildren(
        emptyState({
          title: "对比表已失效",
          text: "参与论文发生变化，请重新生成对比表。",
        })
      );
      exportLink.classList.add("hidden");
      return;
    }
    exportLink.href =
      "/api/v1/batches/" +
      encodeURIComponent(batchId) +
      "/comparisons/" +
      encodeURIComponent(table.table_id) +
      "/export";
    exportLink.classList.remove("hidden");
    view.replaceChildren(renderTable(table, batchId));
  };

  const generateViaAgent = async (ids) => {
    // 结构化意图经统一编排入口（与自然语言同流程），停用或失败时回退直连
    const data = await post("/api/v1/agent", {
      batch_id: batchId,
      text: "",
      action: "comparison",
      paper_ids: ids,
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

  const generateDirect = async (ids) => {
    const data = await post("/api/v1/batches/" + encodeURIComponent(batchId) + "/comparisons", {
      paper_ids: ids,
      dimensions: DIMENSION_ORDER,
      mode: "auto",
    });
    return data.task_id;
  };

  const generate = async () => {
    const ids = selected();
    if (ids.length < 2) return;
    // r11（UF-02）：查重在先——同批次同集合对比任务进行中不重复提交
    if (hasActiveTask(batchId, "compare", ids)) {
      hint.textContent = "同论文集合的对比任务正在执行中，请稍候…";
      return;
    }
    generateBtn.disabled = true;
    hint.textContent = "模型正在阅读论文并比较，请稍候…";
    // r11（AT-01）：提交前固定归属
    const closedBatchId = batchId;
    const closedIds = ids.slice();
    let taskId;
    try {
      taskId = await generateViaAgent(closedIds);
    } catch (agentError) {
      try {
        taskId = await generateDirect(closedIds);
      } catch (error) {
        toastError(error);
        hint.textContent = "生成失败，可重试";
        generateBtn.disabled = false;
        updateState();
        return;
      }
    }
    // r11（AT-02）：202 即登记
    registerTask({ batchId: closedBatchId, taskId, action: "compare", paperIds: closedIds });
    try {
      const handle = pollTask(taskId, {
        onUpdate: (task) => {
          hint.textContent = "生成中 · " + (task.progress && task.progress.stage ? task.progress.stage : "处理中");
          updateTaskEntry(closedBatchId, taskId, { status: "running" });
        },
      });
      const task = await handle.promise;
      if (task.status === "failed") {
        const code = (task.error && task.error.code) || "E_WRITE_FAILED";
        updateTaskEntry(closedBatchId, taskId, {
          status: "failed",
          failureNote: (task.error && task.error.message) || "生成失败",
        });
        throw { code, message: (task.error && task.error.message) || "生成失败" };
      }
      const tableId = task.result && task.result.table_id;
      if (!tableId) throw { code: "E_WRITE_FAILED", message: "任务未返回对比表标识" };
      updateTaskEntry(closedBatchId, taskId, { status: "completed", resultRef: { tableId } });
      const table = await get(
        "/api/v1/batches/" + encodeURIComponent(closedBatchId) + "/comparisons/" + encodeURIComponent(tableId)
      );
      toastSuccess("对比表已生成");
      hint.textContent = "已选择 " + closedIds.length + " 篇论文";
      showTable(table);
      if (ctx.workspace && ctx.workspace.reportViewing) {
        ctx.workspace.reportViewing({ table: tableId });
      }
    } catch (error) {
      toastError(error);
      hint.textContent = "生成失败，可重试";
    } finally {
      generateBtn.disabled = false;
      updateState();
    }
  };
  generateBtn.addEventListener("click", generate);

  page.appendChild(
    el("div", { class: "panel" }, [
      el("div", { class: "panel-head" }, [el("h2", { class: "grow", text: "参与论文" }), hint]),
      el("div", { class: "panel-body stack" }, [
        el("div", { class: "check-list" }, checks.map((item) => item.node)),
        el("div", { class: "row" }, [generateBtn, exportLink]),
      ]),
    ])
  );
  page.appendChild(view);
  // r11（BS-01）：恢复本批次上次查看的对比表（viewing.table）
  const savedViewing = getViewing(batchId);
  if (savedViewing && savedViewing.table) {
    get(
      "/api/v1/batches/" + encodeURIComponent(batchId) + "/comparisons/" + encodeURIComponent(savedViewing.table)
    )
      .then((table) => {
        showTable(table);
        if (ctx.workspace && ctx.workspace.reportViewing) {
          ctx.workspace.reportViewing({ table: savedViewing.table });
        }
      })
      .catch(() => {});
  }
  updateState();
  return () => {
    if (typeof unbindChecks === "function") unbindChecks();
  };
}
