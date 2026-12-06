import { el } from "../dom.js";
import { describeError } from "../api.js";

const ROOT_ID = "toast-root";
const MAX_TOASTS = 4;

function root() {
  let node = document.getElementById(ROOT_ID);
  if (!node) {
    node = el("div", { id: ROOT_ID, class: "toast-stack" });
    document.body.appendChild(node);
  }
  return node;
}

function remove(node) {
  if (node && node.parentNode) {
    node.parentNode.removeChild(node);
  }
}

export function showToast(message, type, detail) {
  const kind = ["success", "error", "warn", "info"].includes(type) ? type : "info";
  const container = root();
  const toast = el("div", { class: "toast toast-" + kind, role: "status" }, [
    el("div", { class: "toast-text" }, [
      el("div", { text: message || "" }),
      detail ? el("div", { class: "small muted", text: detail }) : null,
    ]),
    el(
      "button",
      {
        class: "toast-close",
        type: "button",
        "aria-label": "关闭提示",
        onClick: () => remove(toast),
      },
      "×"
    ),
  ]);
  container.appendChild(toast);
  while (container.children.length > MAX_TOASTS) {
    remove(container.firstElementChild);
  }
  const timeout = kind === "error" ? 7000 : 4000;
  window.setTimeout(() => remove(toast), timeout);
  return toast;
}

export function toastError(error) {
  const code = error && error.code ? " [" + error.code + "]" : "";
  const detail = error && error.detail ? String(error.detail) : "";
  return showToast(describeError(error), "error", code + (detail ? " " + detail : ""));
}

export function toastSuccess(message, detail) {
  return showToast(message, "success", detail);
}

export function toastWarn(message, detail) {
  return showToast(message, "warn", detail);
}

export function toastInfo(message, detail) {
  return showToast(message, "info", detail);
}