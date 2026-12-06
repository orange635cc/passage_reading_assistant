import { el } from "../dom.js";

function modalRoot() {
  let node = document.getElementById("modal-root");
  if (!node) {
    node = el("div", { id: "modal-root" });
    document.body.appendChild(node);
  }
  return node;
}

export function confirmDialog(options) {
  const settings = Object.assign(
    {
      title: "请确认",
      message: "",
      confirmText: "确认",
      cancelText: "取消",
      danger: false,
    },
    options || {}
  );
  return new Promise((resolve) => {
    const previous = document.activeElement;
    const confirmBtn = el(
      "button",
      {
        type: "button",
        class: settings.danger ? "btn btn-danger" : "btn btn-primary",
        text: settings.confirmText,
      },
      null
    );
    const cancelBtn = el(
      "button",
      { type: "button", class: "btn", text: settings.cancelText },
      null
    );
    const dialog = el(
      "div",
      {
        class: "modal",
        role: "dialog",
        "aria-modal": "true",
        "aria-label": settings.title,
        tabindex: "-1",
      },
      [
        el("div", { class: "modal-head", text: settings.title }),
        el("div", { class: "modal-body" }, [
          el("p", { class: "wrap-any", text: settings.message }),
        ]),
        el("div", { class: "modal-actions" }, [cancelBtn, confirmBtn]),
      ]
    );
    const mask = el("div", { class: "modal-mask" }, [dialog]);

    const close = (result) => {
      document.removeEventListener("keydown", onKey, true);
      mask.remove();
      if (previous && typeof previous.focus === "function") {
        previous.focus();
      }
      resolve(result);
    };
    const onKey = (event) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        close(false);
        return;
      }
      if (event.key === "Tab") {
        const focusable = [cancelBtn, confirmBtn].filter((btn) => !btn.disabled);
        const index = focusable.indexOf(document.activeElement);
        event.preventDefault();
        const next = event.shiftKey
          ? focusable[(index <= 0 ? focusable.length : index) - 1]
          : focusable[(index + 1) % focusable.length];
        if (next) next.focus();
      }
    };

    confirmBtn.addEventListener("click", () => close(true));
    cancelBtn.addEventListener("click", () => close(false));
    mask.addEventListener("click", (event) => {
      if (event.target === mask) close(false);
    });
    document.addEventListener("keydown", onKey, true);
    modalRoot().appendChild(mask);
    confirmBtn.focus();
  });
}

export function openDialog(title, contentNodes, actions) {
  const previous = document.activeElement;
  const dialog = el(
    "div",
    {
      class: "modal",
      role: "dialog",
      "aria-modal": "true",
      "aria-label": title,
      tabindex: "-1",
    },
    [
      el("div", { class: "modal-head", text: title }),
      el("div", { class: "modal-body" }, contentNodes),
      el("div", { class: "modal-actions" }, actions || []),
    ]
  );
  const mask = el("div", { class: "modal-mask" }, [dialog]);
  const close = () => {
    document.removeEventListener("keydown", onKey, true);
    mask.remove();
    if (previous && typeof previous.focus === "function") previous.focus();
  };
  const onKey = (event) => {
    if (event.key === "Escape") {
      event.stopPropagation();
      close();
    }
  };
  mask.addEventListener("click", (event) => {
    if (event.target === mask) close();
  });
  document.addEventListener("keydown", onKey, true);
  modalRoot().appendChild(mask);
  dialog.focus();
  return { close, dialog };
}