// r11 论文管理选项卡（spec WS-02 / tasks 7.1）：
// 合并既有 overview.js + upload.js 全部逻辑——上传区在上、论文状态列表在下同屏。
// 行为差异（显式）：上传成功后原地刷新论文状态列表，不再跳转视图。
import { el } from "../dom.js";
import { del, get, describeError, uploadWithProgress } from "../api.js";
import { bus } from "../context.js";
import { pref } from "../store.js";
import { confirmDialog } from "../components/confirm.js";
import { emptyState, errorState } from "../components/empty.js";
import { progressView } from "../components/progress.js";
import { toastError, toastInfo, toastSuccess } from "../components/toast.js";
import { fmtStatus, fmtTime, statusClass } from "../fmt.js";

const MAX_FILES = 5;
const MAX_BYTES = 50 * 1024 * 1024;
const POLL_MS = 2000;

function validateFiles(files) {
  const accepted = [];
  const rejected = [];
  Array.from(files).forEach((file) => {
    const name = (file.name || "").toLowerCase();
    if (!name.endsWith(".pdf")) {
      rejected.push({ file, reason: "仅支持 .pdf 文件" });
    } else if (file.size > MAX_BYTES) {
      rejected.push({ file, reason: "单文件超过 50 MB" });
    } else {
      accepted.push(file);
    }
  });
  if (accepted.length > MAX_FILES) {
    const extra = accepted.splice(MAX_FILES);
    extra.forEach((file) => rejected.push({ file, reason: "单批次最多 5 篇，请分批提交" }));
  }
  return { accepted, rejected };
}

export async function mount(container, ctx) {
  const batchId = ctx.batchId;
  const page = el("section", { class: "stack" });
  container.replaceChildren(page);

  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "论文管理" }),
        el("p", {
          class: "page-sub",
          text: "上传与解析状态：逐篇串行上传，单篇 ≤50 MB，单批次最多 5 篇；PDF 保存在本地数据目录，供原文阅读和引用定位。",
        }),
      ]),
      el("div", { class: "row" }, [
        el("button", { class: "btn", type: "button", text: "刷新", onClick: () => load() }),
      ]),
    ])
  );

  let timer = null;
  let disposed = false;

  const stopPolling = () => {
    if (timer) {
      window.clearInterval(timer);
      timer = null;
    }
  };

  const handleMissing = () => {
    stopPolling();
    ctx.workspace.goHome();
  };

  // --- 上传区（迁移自 upload.js，行为等价；成功后原地刷新）---
  const input = el("input", {
    type: "file",
    accept: ".pdf,application/pdf",
    multiple: "",
    class: "sr-only",
    id: "file-input",
  });
  const pickBtn = el("button", { class: "btn btn-primary", type: "button", text: "选择 PDF 文件" });
  const uploadBtn = el("button", { class: "btn", type: "button", text: "开始上传", disabled: "" });
  pickBtn.addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    applySelection(input.files);
  });

  const summary = el("div", { class: "small muted" });
  const fileList = el("div", { class: "list" });
  const rejectList = el("div", { class: "stack" });

  let accepted = [];
  let rejected = [];
  let busy = false;

  const updateButtons = () => {
    uploadBtn.disabled = busy || accepted.length === 0;
    summary.textContent =
      accepted.length === 0
        ? "尚未选择文件"
        : "已选择 " + accepted.length + " 个文件" + (rejected.length ? "，" + rejected.length + " 个被拒绝" : "");
  };

  const renderRejected = () => {
    rejectList.replaceChildren();
    if (!rejected.length) return;
    const panel = el("div", { class: "panel" }, [
      el("div", { class: "panel-head" }, [el("h2", { text: "已拒绝的文件" })]),
    ]);
    const body = el("div", { class: "list" });
    rejected.forEach((item) => {
      body.appendChild(
        el("div", { class: "list-item" }, [
          el("div", { class: "list-main" }, [
            el("div", { class: "list-title", text: item.file.name }),
            el("div", { class: "list-meta" }, [
              el("span", { text: item.reason }),
              el("span", { text: Math.round(item.file.size / 1024) + " KB" }),
            ]),
          ]),
        ])
      );
    });
    panel.appendChild(body);
    rejectList.appendChild(panel);
  };

  const renderList = () => {
    fileList.replaceChildren();
    if (!accepted.length) {
      fileList.appendChild(
        emptyState({ title: "等待选择文件", text: "点击「选择 PDF 文件」添加待入库文献。" })
      );
      return;
    }
    accepted.forEach((file, index) => {
      const fill = el("div", { class: "progress-fill", style: { width: "0%" } });
      const state = el("span", { class: "small muted", text: "待上传" });
      const row = el("div", { class: "list-item" }, [
        el("div", { class: "list-main stack" }, [
          el("div", { class: "row" }, [
            el("span", { class: "chip", text: String(index + 1) }),
            el("span", { class: "list-title grow", text: file.name }),
            state,
          ]),
          el("div", { class: "progress-track" }, [fill]),
          el("div", {
            class: "small muted",
            text: (file.size / 1024 / 1024).toFixed(2) + " MB",
          }),
        ]),
      ]);
      row.dataset.index = String(index);
      row._fill = fill;
      row._state = state;
      fileList.appendChild(row);
    });
  };

  const applySelection = (files) => {
    if (busy) return;
    const result = validateFiles(files || []);
    accepted = result.accepted;
    rejected = result.rejected;
    renderList();
    renderRejected();
    updateButtons();
    if (rejected.length) {
      toastInfo("有 " + rejected.length + " 个文件未通过初筛", "请查看拒绝清单");
    }
    if ((files || []).length > MAX_FILES) {
      toastError({ code: "E_BATCH_LIMIT", message: "单批次最多 5 篇，请分批提交" });
    }
  };

  const uploadAll = async () => {
    if (busy || !accepted.length) return;
    busy = true;
    updateButtons();
    pickBtn.disabled = true;
    const rows = Array.from(fileList.children);
    let success = 0;
    let failed = 0;
    for (let index = 0; index < accepted.length; index += 1) {
      const file = accepted[index];
      const row = rows[index];
      if (!row) continue;
      const fill = row._fill;
      const state = row._state;
      state.textContent = "上传中";
      try {
        const data = await uploadWithProgress(
          "/api/v1/batches/" + encodeURIComponent(batchId) + "/papers",
          file,
          (percent) => {
            fill.style.width = percent + "%";
            state.textContent = percent + "%";
          }
        );
        fill.style.width = "100%";
        if (data.duplicated) {
          state.textContent = "已存在（" + data.paper_id + "）";
          toastInfo("文件已存在，复用原论文标识", data.paper_id);
          if (data.reparse_hint) {
            toastInfo("需要重建文本？", data.reparse_hint);
          }
        } else {
          state.textContent = "已入库 " + data.paper_id;
          success += 1;
        }
      } catch (error) {
        failed += 1;
        state.textContent = "失败";
        state.style.color = "var(--danger)";
        toastError(error);
      }
    }
    busy = false;
    pickBtn.disabled = false;
    updateButtons();
    pref.set("pr.lastUploadHint", new Date().toISOString());
    if (success > 0) {
      toastSuccess("已提交 " + success + " 篇论文解析");
      load(); // r11 行为差异（显式）：原地刷新论文状态列表，不跳转视图
      return;
    }
    if (failed > 0) {
      toastError({ code: "E_PARSE_FAILED", message: "全部文件上传失败，可直接重试" });
    }
  };

  uploadBtn.addEventListener("click", uploadAll);

  page.appendChild(
    el("div", { class: "panel" }, [
      el("div", { class: "panel-head" }, [
        el("h2", { class: "grow", text: "上传论文" }),
        el("span", { class: "mono small muted", text: batchId }),
      ]),
      el("div", { class: "panel-body stack" }, [
        el("div", { class: "row" }, [pickBtn, uploadBtn, summary]),
        input,
      ]),
    ])
  );
  page.appendChild(
    el("div", { class: "panel" }, [
      el("div", { class: "panel-head" }, [el("h2", { text: "待上传清单" })]),
      fileList,
    ])
  );
  page.appendChild(rejectList);

  // --- 论文状态列表（迁移自 overview.js render/load/polling）---
  const retry = async (paper) => {
    const fileInput = el("input", { type: "file", accept: ".pdf,application/pdf", class: "sr-only" });
    fileInput.addEventListener("change", () => {
      const file = fileInput.files && fileInput.files[0];
      if (!file) {
        toastInfo("请重新选择原 PDF 以重建文本", paper.paper_id);
        return;
      }
      const form = new FormData();
      form.append("file", file, file.name);
      submitReparse(paper, form);
    });
    fileInput.click();
  };

  const submitReparse = async (paper, form) => {
    const xhr = new XMLHttpRequest();
    xhr.open(
      "POST",
      "/api/v1/batches/" +
        encodeURIComponent(batchId) +
        "/papers/" +
        encodeURIComponent(paper.paper_id) +
        "/reparse"
    );
    xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
    xhr.onload = () => {
      let body = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch (error) {
        body = null;
      }
      if (!body || body.ok === false) {
        const info = (body && body.error) || {};
        toastError({ code: info.code, message: info.message, detail: info.detail });
        return;
      }
      toastSuccess("已提交重新解析", paper.paper_id);
      load();
    };
    xhr.onerror = () => toastError({ code: "E_SERVICE_DOWN", message: "请求失败" });
    xhr.send(form);
  };

  const remove = async (paper) => {
    const ok = await confirmDialog({
      title: "移除论文",
      message:
        "移除「" + (paper.title || paper.paper_id) + "」后，其关联速读卡与对比表将同步失效，且不可恢复。",
      confirmText: "移除",
      danger: true,
    });
    if (!ok) return;
    try {
      await del(
        "/api/v1/batches/" +
          encodeURIComponent(batchId) +
          "/papers/" +
          encodeURIComponent(paper.paper_id),
        { confirm: true }
      );
      toastSuccess("已移除论文", paper.paper_id);
      load();
    } catch (error) {
      toastError(error);
    }
  };

  const statusBody = el("div", { class: "stack" });
  page.appendChild(
    el("div", { class: "panel" }, [
      el("div", { class: "panel-head" }, [
        el("h2", { class: "grow", text: "论文状态与提问域" }),
      ]),
      statusBody,
    ])
  );

  const renderStatus = (batch) => {
    statusBody.replaceChildren();
    const papers = batch.papers || [];
    const readable = papers.filter((paper) => paper.status === "readable");

    const domain = el("div", {}, [
      readable.length
        ? el("div", { class: "row" }, [
            el("span", { class: "small muted", text: "可提问论文：" }),
            ...readable.map((paper) =>
              el("span", { class: "chip" }, [
                el("span", { class: "mono", text: paper.paper_id }),
                el("span", { text: paper.title || "" }),
              ])
            ),
          ])
        : el("p", {
            class: "small muted",
            text: "暂无「可提问」论文，等待解析完成后即可提问。",
          }),
    ]);
    statusBody.appendChild(domain);

    const list = el("div", { class: "list" });
    statusBody.appendChild(list);

    if (!papers.length) {
      list.appendChild(
        emptyState({
          title: "批次中还没有论文",
          text: "在上方上传 1–5 篇同主题 PDF 开始整理。",
        })
      );
      return;
    }

    papers.forEach((paper) => {
      const actions = el("div", { class: "row" });
      if (paper.status === "readable") {
        actions.appendChild(el("button", {
          class: "btn btn-sm btn-primary", type: "button", text: "阅读 PDF",
          onClick: () => ctx.workspace.openSource({ paper_id: paper.paper_id, page: 1, para: null, quote: "", label: paper.title || paper.paper_id }),
        }));
        actions.appendChild(
          el("button", {
            class: "btn btn-sm",
            type: "button",
            text: "生成速读卡",
            onClick: () => ctx.workspace.switchTab("card"),
          })
        );
      }
      if (["failed", "unsupported", "interrupted"].includes(paper.status)) {
        actions.appendChild(
          el("button", {
            class: "btn btn-sm",
            type: "button",
            text: "重新解析",
            onClick: () => retry(paper),
          })
        );
      }
      actions.appendChild(
        el("button", {
          class: "btn btn-sm btn-danger",
          type: "button",
          text: "移除",
          onClick: () => remove(paper),
        })
      );
      list.appendChild(
        el("div", { class: "list-item" }, [
          el("div", { class: "list-main stack" }, [
            el("div", { class: "row" }, [
              el("span", { class: "mono strong", text: paper.paper_id }),
              el("span", { class: statusClass(paper.status), text: fmtStatus(paper.status) }),
              el("span", { class: "small muted", text: (paper.pages || paper.page_count || 0) + " 页" }),
              el("span", { class: "small muted", text: "v" + (paper.version || 1) }),
            ]),
            el("div", { class: "list-title", text: paper.title || "未识别标题" }),
            ["parsing", "interrupted", "pending"].includes(paper.status)
              ? progressView(paper, { onRetry: retry })
              : null,
            paper.failure
              ? el("div", {
                  class: "small",
                  style: { color: "var(--danger)" },
                  text: (paper.failure.code || "") + "：" + (paper.failure.message || "解析失败"),
                })
              : null,
          ]),
          actions,
        ])
      );
    });
  };

  const schedulePolling = (batch) => {
    stopPolling();
    const parsing = (batch.papers || []).some((paper) =>
      ["parsing", "pending"].includes(paper.status)
    );
    if (!parsing || disposed) return;
    timer = window.setInterval(() => load(true), POLL_MS);
  };

  const load = async (isPoll) => {
    try {
      const batch = await get("/api/v1/batches/" + encodeURIComponent(batchId));
      if (disposed) return;
      renderStatus(batch);
      schedulePolling(batch);
    } catch (error) {
      if (disposed) return;
      if (error.code === "E_NOT_FOUND") {
        handleMissing();
        return;
      }
      if (!isPoll) {
        statusBody.replaceChildren(errorState(error, { onRetry: () => load() }));
      }
      if (error.code === "E_SERVICE_DOWN") {
        stopPolling();
      }
    }
  };

  renderList();
  updateButtons();
  await load();

  return () => {
    disposed = true;
    stopPolling();
  };
}
