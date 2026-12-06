export function text(value) {
  return document.createTextNode(value === null || value === undefined ? "" : String(value));
}

export function escapeHtml(value) {
  return String(value === null || value === undefined ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function applyAttrs(node, attrs) {
  if (!attrs) return;
  Object.keys(attrs).forEach((key) => {
    const value = attrs[key];
    if (value === null || value === undefined || value === false) return;
    if (key === "text") {
      node.textContent = String(value);
      return;
    }
    if (key === "class") {
      node.className = String(value);
      return;
    }
    if (key === "dataset") {
      Object.keys(value).forEach((name) => {
        node.dataset[name] = String(value[name]);
      });
      return;
    }
    if (key === "style") {
      Object.keys(value).forEach((name) => {
        node.style.setProperty(name, String(value[name]));
      });
      return;
    }
    if (key.startsWith("on") && typeof value === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), value);
      return;
    }
    if (key === "value" && "value" in node) {
      node.value = value;
      return;
    }
    if (value === true) {
      node.setAttribute(key, "");
      return;
    }
    node.setAttribute(key, String(value));
  });
}

function appendChildren(node, children) {
  if (children === null || children === undefined) return;
  if (Array.isArray(children)) {
    children.forEach((child) => appendChildren(node, child));
    return;
  }
  if (children instanceof Node) {
    node.appendChild(children);
    return;
  }
  node.appendChild(text(children));
}

export function el(tag, attrs, children) {
  const node = document.createElement(tag);
  applyAttrs(node, attrs);
  appendChildren(node, children);
  return node;
}

export function clear(node) {
  while (node && node.firstChild) {
    node.removeChild(node.firstChild);
  }
  return node;
}

export function on(node, event, handler, options) {
  node.addEventListener(event, handler, options);
  return () => node.removeEventListener(event, handler, options);
}

export function mount(parent, ...children) {
  clear(parent);
  appendChildren(parent, children);
  return parent;
}