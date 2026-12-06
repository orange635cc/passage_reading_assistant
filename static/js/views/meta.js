import { el } from "../dom.js";
import { get, patch, describeError } from "../api.js";
import { bus } from "../context.js";
import { openDialog } from "../components/confirm.js";
import { emptyState, errorState } from "../components/empty.js";
import { toastError, toastSuccess } from "../components/toast.js";
import { displayOrUnknown, fmtStatus, statusClass } from "../fmt.js";

const FIELD_LABELS = {
  title: "标题",
  authors: "作者",
  year: "年份",
  venue: "出版物",
  doi: "DOI",
};
const SOURCE_LABELS = {
  model: "模型识别",
  filename: "文件名识别",
  homepage: "首页识别",
  auto_homepage: "首页识别",
  auto_fileprop: "文件属性",
  user: "人工更正",
  "未识别": "未识别",
};
const ENRICH_STATUS_LABELS = {
  ok: "已补齐",
  failed: "补齐失败",
  skipped: "已跳过",
};

function sourceChips(sources) {
  const row = el("div", { class: "row" });
  Object.keys(sources || {}).forEach((field) => {
    row.appendChild(
      el("span", {
        class: "chip",
        text: (FIELD_LABELS[field] || field) + "：" + (SOURCE_LABELS[sources[field]] || sources[field]),
      })
    );
  });
  if (!row.children.length) {
    row.appendChild(el("span", { class: "small muted", text: "来源未记录" }));
  }
  return row;
}

function openEditor(batchId, item, onDone) {
  const meta = item.meta || {};
  const titleInput = el("input", { class: "input", type: "text", value: displayOrUnknown(meta.title) });
  const authorsInput = el("input", {
    class: "input",
    type: "text",
    value: Array.isArray(meta.authors) ? meta.authors.join("、") : "",
    placeholder: "多个作者用顿号分隔",
  });
  const yearInput = el("input", {
    class: "input",
    type: "text",
    inputmode: "numeric",
    value: meta.year && meta.year !== "未识别" ? String(meta.year) : "",
    placeholder: "例如 2024",
  });
  const venueInput = el("input", { class: "input", type: "text", value: displayOrUnknown(meta.venue) });
  const doiInput = el("input", { class: "input", type: "text", value: displayOrUnknown(meta.doi) });
  const errorLine = el("div", { class: "field-error small" });
  const saveBtn = el("button", { class: "btn btn-primary", type: "button", text: "保存更正" });
  const cancelBtn = el("button", { class: "btn", type: "button", text: "取消" });

  const body = el("div", { class: "stack" }, [
    el("p", { class: "small muted", text: "仅更正元数据，不改动论文正文；人工更正的值优先级最高。" }),
    el("label", { class: "field" }, [el("span", { class: "field-label", text: "标题" }), titleInput]),
    el("label", { class: "field" }, [el("span", { class: "field-label", text: "作者" }), authorsInput]),
    el("div", { class: "form-grid" }, [
      el("label", { class: "field" }, [el("span", { class: "field-label", text: "年份" }), yearInput]),
      el("label", { class: "field" }, [el("span", { class: "field-label", text: "出版物" }), venueInput]),
    ]),
    el("label", { class: "field" }, [el("span", { class: "field-label", text: "DOI（仅在原文出现时填写）" }), doiInput]),
    errorLine,
  ]);
  const dialog = openDialog("更正元数据 · " + item.paper_id, body, [cancelBtn, saveBtn]);
  cancelBtn.addEventListener("click", () => dialog.close());

  saveBtn.addEventListener("click", async () => {
    errorLine.textContent = "";
    const fields = {};
    const title = titleInput.value.trim();
    if (title && title !== "未识别") fields.title = title;
    const authors = authorsInput.value
      .split(/[,，、;；]/)
      .map((name) => name.trim())
      .filter(Boolean);
    authors.forEach((name) => {
      if (name.length > 100) {
        errorLine.textContent = "单个作者不能超过 100 字符";
      }
    });
    if (errorLine.textContent) return;
    if (JSON.stringify(authors) !== JSON.stringify(meta.authors || [])) fields.authors = authors;
    const year = yearInput.value.trim();
    if (year) {
      if (!/^\d{4}$/.test(year)) {
        errorLine.textContent = "年份必须为四位数字";
        return;
      }
      const numeric = Number(year);
      if (numeric < 1900 || numeric > new Date().getFullYear()) {
        errorLine.textContent = "年份需在 1900 至当前年份之间";
        return;
      }
      fields.year = numeric;
    } else if (meta.year && meta.year !== "未识别") {
      fields.year = "";
    }
    const venue = venueInput.value.trim();
    if (venue && venue !== "未识别") {
      if (venue.length > 200) {
        errorLine.textContent = "出版物不能超过 200 字符";
        return;
      }
      fields.venue = venue;
    } else if (meta.venue && meta.venue !== "未识别") {
      fields.venue = "";
    }
    const doi = doiInput.value.trim();
    if (doi && doi !== "未识别") fields.doi = doi;
    else if (meta.doi && meta.doi !== "未识别") fields.doi = "";
    if (!Object.keys(fields).length) {
      errorLine.textContent = "没有需要保存的字段";
      return;
    }
    saveBtn.disabled = true;
    try {
      await patch(
        "/api/v1/batches/" +
          encodeURIComponent(batchId) +
          "/papers/" +
          encodeURIComponent(item.paper_id) +
          "/metadata",
        { fields }
      );
      toastSuccess("元数据已更正", item.paper_id);
      dialog.close();
      onDone();
    } catch (error) {
      errorLine.textContent = describeError(error);
    } finally {
      saveBtn.disabled = false;
    }
  });
}

export async function mount(container, ctx) {
  const batchId = ctx.batchId;
  const page = el("section", { class: "stack" });
  container.replaceChildren(page);
  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "元数据" }),
        el("p", { class: "page-sub", text: "自动识别标题、作者、年份与出版物；冲突字段并列展示，不自动择优。" }),
      ]),
    ])
  );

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

  const qInput = el("input", { class: "input", type: "text", placeholder: "标题关键词" });
  const authorInput = el("input", { class: "input", type: "text", placeholder: "作者" });
  const yearInput = el("input", { class: "input", type: "text", placeholder: "年份" });
  const venueInput = el("input", { class: "input", type: "text", placeholder: "出版物" });
  const statusSelect = el("select", { class: "select" }, [
    el("option", { value: "", text: "全部状态" }),
    el("option", { value: "readable", text: "可提问" }),
    el("option", { value: "failed", text: "解析失败" }),
    el("option", { value: "unsupported", text: "不支持" }),
    el("option", { value: "interrupted", text: "已中断" }),
  ]);
  const searchBtn = el("button", { class: "btn btn-primary", type: "button", text: "筛选" });
  const resetBtn = el("button", { class: "btn", type: "button", text: "重置" });
  const result = el("div", { class: "stack" });

  const load = async () => {
    result.replaceChildren(el("p", { class: "loading", text: "加载中…" }));
    const params = new URLSearchParams();
    if (qInput.value.trim()) params.set("q", qInput.value.trim());
    if (authorInput.value.trim()) params.set("author", authorInput.value.trim());
    if (yearInput.value.trim()) params.set("year", yearInput.value.trim());
    if (venueInput.value.trim()) params.set("venue", venueInput.value.trim());
    if (statusSelect.value) params.set("status", statusSelect.value);
    try {
      let data = await get(
        "/api/v1/batches/" + encodeURIComponent(batchId) + "/metadata?" + params.toString()
      );
      const agentResult = ctx.workspace && ctx.workspace.agentResults && ctx.workspace.agentResults.meta;
      if (agentResult && !params.toString()) {
        const ids = new Set((agentResult.items || []).map((item) => item.paper_id));
        data.items = data.items.filter((item) => ids.has(item.paper_id));
        data.total = data.items.length;
      }
      result.replaceChildren();
      if (!(data.items || []).length) {
        result.appendChild(
          emptyState({ title: "无匹配结果", text: "请调整筛选条件后重试。" })
        );
        return;
      }
      const panel = el("div", { class: "panel" }, [
        el("div", { class: "panel-head" }, [
          el("h2", { class: "grow", text: "元数据清单" }),
          el("span", { class: "small muted", text: "共 " + data.total + " 条" }),
        ]),
      ]);
      const list = el("div", { class: "list" });
      data.items.forEach((item) => {
        const meta = item.meta || {};
        const conflicts = item.conflicts || [];
        const editBtn = el("button", { class: "btn btn-sm", type: "button", text: "更正" });
        editBtn.addEventListener("click", () => openEditor(batchId, item, load));
        const conflictBox = conflicts.length
          ? el("div", { class: "error-box stack" }, [
              el("div", { class: "small strong", text: "字段冲突（请人工确认）" }),
              ...conflicts.map((conflict) =>
                el("div", { class: "small wrap-any" }, [
                  el("span", { class: "strong", text: (FIELD_LABELS[conflict.field] || conflict.field) + "：" }),
                  el("span", { text: (conflict.values || []).join(" ／ ") }),
                ])
              ),
            ])
          : null;
        list.appendChild(
          el("div", { class: "list-item" }, [
            el("div", { class: "list-main stack" }, [
              el("div", { class: "row" }, [
                el("span", { class: "mono strong", text: item.paper_id }),
                el("span", { class: statusClass(item.status), text: fmtStatus(item.status) }),
                ENRICH_STATUS_LABELS[item.enrich_status]
                  ? el("span", {
                      class: "chip",
                      text: ENRICH_STATUS_LABELS[item.enrich_status],
                    })
                  : null,
              ]),
              el("dl", { class: "kv" }, [
                el("dt", { text: "标题" }),
                el("dd", { text: displayOrUnknown(meta.title) }),
                el("dt", { text: "作者" }),
                el("dd", { text: displayOrUnknown(meta.authors) }),
                el("dt", { text: "年份" }),
                el("dd", { text: displayOrUnknown(meta.year) }),
                el("dt", { text: "出版物" }),
                el("dd", { text: displayOrUnknown(meta.venue) }),
                el("dt", { text: "DOI" }),
                el("dd", { text: displayOrUnknown(meta.doi) }),
              ]),
              sourceChips(item.sources),
              conflictBox,
              (item.similar_to || []).length
                ? el("div", {
                    class: "small muted",
                    text: "疑似同名：" + item.similar_to.join("、") + "（按论文标识区分，不合并）",
                  })
                : null,
            ]),
            editBtn,
          ])
        );
      });
      panel.appendChild(list);
      result.appendChild(panel);
    } catch (error) {
      result.replaceChildren(errorState(error, { onRetry: load }));
    }
  };

  searchBtn.addEventListener("click", load);
  resetBtn.addEventListener("click", () => {
    if (ctx.workspace && ctx.workspace.agentResults) delete ctx.workspace.agentResults.meta;
    qInput.value = "";
    authorInput.value = "";
    yearInput.value = "";
    venueInput.value = "";
    statusSelect.value = "";
    load();
  });
  [qInput, authorInput, yearInput, venueInput].forEach((input) =>
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter") load();
    })
  );

  page.appendChild(
    el("div", { class: "panel" }, [
      el("div", { class: "panel-head" }, [el("h2", { text: "筛选" })]),
      el("div", { class: "panel-body" }, [
        el("div", { class: "filter-row" }, [
          qInput,
          authorInput,
          yearInput,
          venueInput,
          statusSelect,
          searchBtn,
          resetBtn,
        ]),
      ]),
    ])
  );
  page.appendChild(result);
  await load();
  return null;
}
