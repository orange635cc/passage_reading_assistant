import { el } from "../dom.js";
import { describeError } from "../api.js";

export function emptyState(options) {
  const settings = Object.assign(
    { title: "暂无内容", text: "", actionLabel: "", onAction: null },
    options || {}
  );
  return el("div", { class: "empty" }, [
    el("div", { class: "empty-icon" }),
    el("div", { class: "empty-title", text: settings.title }),
    settings.text ? el("div", { class: "empty-text", text: settings.text }) : null,
    settings.actionLabel && settings.onAction
      ? el(
          "button",
          {
            class: "btn btn-primary",
            type: "button",
            text: settings.actionLabel,
            onClick: settings.onAction,
          },
          null
        )
      : null,
  ]);
}

export function errorState(error, options) {
  const settings = Object.assign({ onRetry: null }, options || {});
  return el("div", { class: "error-box stack" }, [
    el("div", { class: "row" }, [
      el("span", { class: "error-code", text: (error && error.code) || "E_SERVICE_DOWN" }),
      el("span", { class: "strong", text: describeError(error) }),
    ]),
    error && error.detail
      ? el("div", { class: "small muted wrap-any", text: String(error.detail) })
      : null,
    settings.onRetry
      ? el(
          "button",
          {
            class: "btn btn-sm",
            type: "button",
            text: "重试",
            onClick: settings.onRetry,
          },
          null
        )
      : null,
  ]);
}

export function startupGuide(onRetry) {
  const command = "python server.py";
  const code = el("code", { class: "code-block", text: command });
  const copyBtn = el("button", { class: "btn btn-sm", type: "button", text: "复制命令" });
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(command);
      copyBtn.textContent = "已复制";
    } catch (error) {
      copyBtn.textContent = "请手动复制";
    }
  });
  return el("div", { class: "empty" }, [
    el("div", { class: "empty-icon" }),
    el("div", { class: "empty-title", text: "本地服务未启动" }),
    el("div", {
      class: "empty-text",
      text: "请在项目目录执行下面的命令后刷新页面。服务仅监听本机回环地址。",
    }),
    code,
    el("div", { class: "row" }, [
      copyBtn,
      onRetry
        ? el(
            "button",
            {
              class: "btn btn-primary btn-sm",
              type: "button",
              text: "重新连接",
              onClick: onRetry,
            },
            null
          )
        : null,
    ]),
  ]);
}