// r11 批次首页（spec HP-01~06 / design 2.5）：
// 批次卡片列表 + 新建 + 设置入口；点击卡片进入批次工作空间。
// 数据流迁移自 views/batches.js（load/create/delete 原样），呈现改为卡片。
import { el } from "../dom.js";
import { del, get, post, describeError } from "../api.js";
import { bus } from "../context.js";
import { confirmDialog } from "../components/confirm.js";
import { emptyState, errorState } from "../components/empty.js";
import { toastError, toastSuccess } from "../components/toast.js";
import { fmtStatus, fmtTime, statusClass } from "../fmt.js";
import { disposeBatchState, pruneBatchStates } from "../batch_state.js";

export async function mount(container) {
  const page = el("section", { class: "stack" });
  container.replaceChildren(page);

  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "批次首页" }),
        el("p", {
          class: "page-sub",
          text: "每个批次拥有独立的论文、结果与助手对话。点击卡片进入该批次的工作空间。",
        }),
      ]),
      el("button", {
        class: "btn",
        type: "button",
        text: "全局设置",
        "aria-label": "打开全局设置（运行设置、存储与备份、术语表）",
        onClick: () => bus.openSettings(),
      }),
    ])
  );

  // --- 新建批次（HP-02：主题校验就地、创建即入工作空间）---
  const topicInput = el("input", {
    class: "input",
    type: "text",
    maxlength: "50",
    placeholder: "例如：大模型检索增强生成",
    "aria-label": "批次主题",
  });
  const hint = el("div", { class: "field-error small", text: "" });
  const createBtn = el("button", { class: "btn btn-primary", type: "button", text: "创建并进入" });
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
      el("h2", { class: "grow", text: "批次卡片" }),
      el("span", { class: "small muted", text: "加载中…" }),
    ]),
  ]);
  const listBody = el("div", { class: "section-grid" });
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
      // HP-02：创建成功直达新批次工作空间（论文管理选项卡）
      bus.openBatch(data.batch_id, "papers");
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

  // --- 删除（HP-04：危险操作确认 + 批次级状态清理 BS-06）---
  const removeBatch = async (batch) => {
    const ok = await confirmDialog({
      title: "删除批次",
      message:
        "将删除批次「" +
        (batch.topic || "未命名") +
        "」的全部论文、速读卡、对比表与记录，其他批次不受影响。",
      confirmText: "删除",
      danger: true,
    });
    if (!ok) return;
    try {
      await del("/api/v1/batches/" + encodeURIComponent(batch.batch_id), { confirm: true });
      toastSuccess("批次已删除");
      disposeBatchState(batch.batch_id); // 同步清理该批次前端状态
      load();
    } catch (error) {
      toastError(error);
    }
  };

  // --- 卡片列表（HP-01：五项信息 + 键盘可达）---
  const renderCard = (batch) => {
    const usedUpdated = Boolean(batch.updated_at && batch.updated_at !== batch.created_at);
    const openBatch = () => bus.openBatch(batch.batch_id, undefined);
    const card = el("div", {
      class: "batch-card panel",
      tabindex: "0",
      role: "button",
      "aria-label": "打开批次 " + (batch.topic || batch.batch_id),
    });
    card.addEventListener("click", (event) => {
      if (event.target.closest("button")) return; // 按钮点击不触发整卡打开
      openBatch();
    });
    card.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openBatch();
      }
    });
    const openBtn = el("button", { class: "btn btn-sm btn-primary", type: "button", text: "打开批次" });
    openBtn.addEventListener("click", openBatch);
    const delBtn = el("button", {
      class: "btn btn-sm btn-danger",
      type: "button",
      text: "删除",
      "aria-label": "删除批次 " + (batch.topic || batch.batch_id),
    });
    delBtn.addEventListener("click", () => removeBatch(batch));
    card.appendChild(
      el("div", { class: "panel-body stack" }, [
        el("div", { class: "row" }, [
          el("div", { class: "grow" }, [
            el("div", { class: "list-title", text: batch.topic || "未命名批次" }),
            el("span", { class: "mono small muted", text: batch.batch_id }),
          ]),
        ]),
        el("div", { class: "list-meta" }, [
          el("span", { class: statusClass(batch.status), text: fmtStatus(batch.status) }),
          el("span", { text: "论文 " + (batch.paper_count || 0) + " 篇" }),
          el("span", {
            text: (usedUpdated ? "最近使用 " : "创建于 ") + fmtTime(batch.updated_at || batch.created_at),
            title: usedUpdated ? undefined : "该批次暂无活动记录，展示创建时间",
          }),
        ]),
        el("div", { class: "row" }, [openBtn, delBtn]),
      ])
    );
    return card;
  };

  const renderList = (items) => {
    listBody.replaceChildren();
    counter.textContent = "共 " + items.length + " 个批次";
    // 孤儿批次级状态对账清理（BS-06）
    pruneBatchStates(items.map((batch) => batch.batch_id));
    if (!items.length) {
      listBody.appendChild(
        emptyState({
          title: "还没有批次",
          text: "先在上方填写主题创建批次，再进入工作空间上传 PDF。",
        })
      );
      return;
    }
    items.forEach((batch) => listBody.appendChild(renderCard(batch)));
  };

  // --- 加载（HP-03：错误态 + 重试，不缓存半成品）---
  const load = async () => {
    try {
      const data = await get("/api/v1/batches");
      renderList(data.items || []);
    } catch (error) {
      listBody.replaceChildren();
      listBody.appendChild(errorState(error, { onRetry: load }));
      counter.textContent = "加载失败";
    }
  };

  await load();
  return null;
}