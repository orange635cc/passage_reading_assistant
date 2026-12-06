import { el } from "../dom.js";
import { del, get, post, describeError } from "../api.js";
import { bus } from "../context.js";
import { confirmDialog } from "../components/confirm.js";
import { emptyState, errorState } from "../components/empty.js";
import { toastError, toastSuccess } from "../components/toast.js";
import { fmtStatus, fmtTime, statusClass } from "../fmt.js";

export async function mount(container) {
  const page = el("section", { class: "stack" });
  container.replaceChildren(page);

  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "批次" }),
        el("p", { class: "page-sub", text: "每个批次承载同一主题的 1–5 篇论文，可分别创建与清理。" }),
      ]),
    ])
  );

  const topicInput = el("input", {
    class: "input",
    type: "text",
    maxlength: "50",
    placeholder: "例如：大模型检索增强生成",
    "aria-label": "批次主题",
  });
  const hint = el("div", { class: "field-error small", text: "" });
  const createBtn = el("button", { class: "btn btn-primary", type: "button", text: "创建批次" });
  const createPanel = el("form", { class: "panel", novalidate: "" }, [
    el("div", { class: "panel-head" }, [el("h2", { text: "新建批次" })]),
    el("div", { class: "panel-body stack" }, [
      el("label", { class: "field" }, [
        el("span", { class: "field-label", text: "主题" }),
        topicInput,
        hint,
      ]),
      el("div", { class: "row" }, [createBtn]),
    ]),
  ]);

  const listPanel = el("div", { class: "panel" }, [
    el("div", { class: "panel-head" }, [
      el("h2", { class: "grow", text: "批次列表" }),
      el("span", { class: "small muted", text: "加载中…" }),
    ]),
  ]);
  const listBody = el("div", { class: "list" });
  listPanel.appendChild(listBody);
  page.appendChild(createPanel);
  page.appendChild(listPanel);
  const counter = listPanel.querySelector(".small.muted");

  const create = async () => {
    const topic = topicInput.value.trim();
    if (!topic) {
      hint.textContent = "请输入批次主题";
      topicInput.focus();
      return;
    }
    if (topic.length > 50) {
      hint.textContent = "主题最多 50 字";
      topicInput.focus();
      return;
    }
    hint.textContent = "";
    createBtn.disabled = true;
    try {
      const data = await post("/api/v1/batches", { topic });
      toastSuccess("已创建批次", data.batch_id);
      topicInput.value = "";
      bus.setBatch(data.batch_id);
      bus.navigate("overview");
    } catch (error) {
      hint.textContent = describeError(error);
      toastError(error);
    } finally {
      createBtn.disabled = false;
    }
  };
  createBtn.addEventListener("click", create);
  createPanel.addEventListener("submit", (event) => {
    event.preventDefault();
    create();
  });
  topicInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      create();
    }
  });

  const removeBatch = async (batch) => {
    const ok = await confirmDialog({
      title: "删除批次",
      message: "将删除批次「" + batch.topic + "」的全部论文、速读卡、对比表与记录，其他批次不受影响。",
      confirmText: "删除",
      danger: true,
    });
    if (!ok) return;
    try {
      await del("/api/v1/batches/" + encodeURIComponent(batch.batch_id), { confirm: true });
      toastSuccess("批次已删除");
      if (bus.getBatchId() === batch.batch_id) {
        bus.setBatch(null);
      }
      load();
    } catch (error) {
      toastError(error);
    }
  };

  const renderList = (items) => {
    listBody.replaceChildren();
    counter.textContent = "共 " + items.length + " 个批次";
    if (!items.length) {
      listBody.appendChild(
        emptyState({
          title: "还没有批次",
          text: "先在上方填写主题创建批次，再逐篇上传 PDF。",
        })
      );
      return;
    }
    items.forEach((batch) => {
      const openBtn = el("button", { class: "btn btn-sm btn-primary", type: "button", text: "打开" });
      openBtn.addEventListener("click", () => {
        bus.setBatch(batch.batch_id);
        bus.navigate("overview");
      });
      const delBtn = el("button", { class: "btn btn-sm btn-danger", type: "button", text: "删除" });
      delBtn.addEventListener("click", () => removeBatch(batch));
      listBody.appendChild(
        el("div", { class: "list-item" }, [
          el("div", { class: "list-main" }, [
            el("div", { class: "list-title", text: batch.topic || "未命名批次" }),
            el("div", { class: "list-meta" }, [
              el("span", { class: statusClass(batch.status), text: fmtStatus(batch.status) }),
              el("span", { text: "论文 " + (batch.paper_count || 0) + " 篇" }),
              el("span", { text: "创建于 " + fmtTime(batch.created_at) }),
              el("span", { class: "mono", text: batch.batch_id }),
            ]),
          ]),
          el("div", { class: "row" }, [openBtn, delBtn]),
        ])
      );
    });
  };

  const load = async () => {
    try {
      const data = await get("/api/v1/batches");
      renderList(data.items || []);
    } catch (error) {
      listBody.replaceChildren(errorState(error, { onRetry: load }));
      counter.textContent = "加载失败";
    }
  };

  await load();
  return null;
}