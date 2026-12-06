import { el } from "../dom.js";
import { uploadWithProgress, describeError } from "../api.js";
import { bus } from "../context.js";
import { pref } from "../store.js";
import { emptyState } from "../components/empty.js";
import { toastError, toastInfo, toastSuccess } from "../components/toast.js";

const MAX_FILES = 5;
const MAX_BYTES = 50 * 1024 * 1024;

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

export async function mount(container) {
  const batchId = bus.getBatchId();
  const page = el("section", { class: "stack" });
  container.replaceChildren(page);

  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "上传论文" }),
        el("p", {
          class: "page-sub",
          text: "逐篇串行上传，单篇 ≤50 MB，单批次最多 5 篇；数据目录内不保存 PDF 副本。",
        }),
      ]),
    ])
  );

  if (!batchId) {
    page.appendChild(
      emptyState({
        title: "尚未选择批次",
        text: "请先创建或打开一个批次，再上传论文。",
        actionLabel: "前往批次",
        onAction: () => bus.navigate("batches"),
      })
    );
    return null;
  }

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
      bus.navigate("overview");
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
        el("h2", { class: "grow", text: "当前批次" }),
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

  renderList();
  updateButtons();
  return null;
}