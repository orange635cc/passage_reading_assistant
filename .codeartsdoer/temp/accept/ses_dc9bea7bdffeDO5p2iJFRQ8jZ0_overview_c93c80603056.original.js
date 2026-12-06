import { el } from "../dom.js";
import { del, get, post, describeError } from "../api.js";
import { bus } from "../context.js";
import { confirmDialog } from "../components/confirm.js";
import { emptyState, errorState } from "../components/empty.js";
import { progressView } from "../components/progress.js";
import { toastError, toastInfo, toastSuccess } from "../components/toast.js";
import { fmtStatus, fmtTime, statusClass } from "../fmt.js";

const POLL_MS = 2000;

export async function mount(container) {
  const batchId = bus.getBatchId();
  const page = el("section", { class: "stack" });
  container.replaceChildren(page);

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

  let timer = null;
  let disposed = false;

  const head = el("div", { class: "page-head" });
  const body = el("div", { class: "stack" });
  page.appendChild(head);
  page.appendChild(body);

  const stopPolling = () => {
    if (timer) {
      window.clearInterval(timer);
      timer = null;
    }
  };

  const handleMissing = () => {
    stopPolling();
    bus.setBatch(null);
    bus.navigate("batches");
  };

  const retry = async (paper) => {
    const input = el("input", { type: "file", accept: ".pdf,application/pdf", class: "sr-only" });
    input.addEventListener("change", () => {
      const file = input.files && input.files[0];
      if (!file) {
        toastInfo("本地不保存原文，请重新上传原 PDF 以重建文本", paper.paper_id);
        return;
      }
      const form = new FormData();
      form.append("file", file, file.name);
      submitReparse(paper, form);
    });
    input.click();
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

  const render = (batch) => {
    head.replaceChildren(
      el("div", { class: "grow" }, [
        el("h1", { text: batch.topic || "未命名批次" }),
        el("p", { class: "page-sub" }, [
          el("span", { class: statusClass(batch.status), text: fmtStatus(batch.status) }),
          el("span", { text: " · 论文 " + (batch.paper_count || 0) + " 篇" }),
          el("span", { text: " · 创建于 " + fmtTime(batch.created_at) }),
        ]),
      ]),
      el("div", { class: "row" }, [
        el("button", {
          class: "btn btn-primary",
          type: "button",
          text: "上传论文",
          onClick: () => bus.navigate("upload"),
        }),
        el("button", {
          class: "btn",
          type: "button",
          text: "概念问答",
          onClick: () => bus.navigate("qa"),
        }),
        el("button", {
          class: "btn",
          type: "button",
          text: "速读卡",
          onClick: () => bus.navigate("card"),
        }),
        el("button", {
          class: "btn",
          type: "button",
          text: "刷新",
          onClick: () => load(),
        }),
      ])
    );

    body.replaceChildren();
    const papers = batch.papers || [];
    const readable = papers.filter((paper) => paper.status === "readable");

    const domain = el("div", { class: "panel" }, [
      el("div", { class: "panel-head" }, [el("h2", { text: "当前提问域" })]),
      el("div", { class: "panel-body" }, [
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
      ]),
    ]);
    body.appendChild(domain);

    const panel = el("div", { class: "panel" }, [
      el("div", { class: "panel-head" }, [
        el("h2", { class: "grow", text: "论文状态" }),
        el("span", { class: "small muted", text: papers.length + " 篇" }),
      ]),
    ]);
    const list = el("div", { class: "list" });
    panel.appendChild(list);
    body.appendChild(panel);

    if (!papers.length) {
      list.appendChild(
        emptyState({
          title: "批次中还没有论文",
          text: "上传 1–5 篇同主题 PDF 开始整理。",
          actionLabel: "上传论文",
          onAction: () => bus.navigate("upload"),
        })
      );
      return;
    }

    papers.forEach((paper) => {
      const actions = el("div", { class: "row" });
      if (paper.status === "readable") {
        actions.appendChild(
          el("button", {
            class: "btn btn-sm",
            type: "button",
            text: "生成速读卡",
            onClick: () => bus.navigate("card"),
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
      render(batch);
      schedulePolling(batch);
    } catch (error) {
      if (disposed) return;
      if (error.code === "E_NOT_FOUND") {
        handleMissing();
        return;
      }
      if (!isPoll) {
        body.replaceChildren(errorState(error, { onRetry: () => load() }));
      }
      if (error.code === "E_SERVICE_DOWN") {
        stopPolling();
      }
    }
  };

  await load();

  return () => {
    disposed = true;
    stopPolling();
  };
}