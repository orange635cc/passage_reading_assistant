// r16 4.1/4.2 公式解析与本地 KaTeX 渲染（零 CDN、无运行时 npm；动态加载 vendor）。
// parseMathSegments 为纯函数；renderRichText 在浏览器侧按需加载 /vendor/katex。

export const R16_VENDORED_MATH_ENABLED = true;

function findInlineEnd(source, from) {
  for (let j = from; j < source.length; j += 1) {
    if (source[j] === "$" && source[j - 1] !== "\\" && !/\s/.test(source[j - 1] || "")) {
      return j;
    }
  }
  return -1;
}

// 切分文本为 text / inline / block 片段；代码块内不解析；未配对/空公式按原文保留。
export function parseMathSegments(text) {
  const source = String(text == null ? "" : text);
  const segments = [];
  let buffer = "";
  let i = 0;
  const flush = () => {
    if (buffer) {
      segments.push({ type: "text", text: buffer });
      buffer = "";
    }
  };
  while (i < source.length) {
    if (source.startsWith("```", i)) {
      const end = source.indexOf("```", i + 3);
      const stop = end === -1 ? source.length : end + 3;
      buffer += source.slice(i, stop);
      i = stop;
      continue;
    }
    if (source.startsWith("$$", i)) {
      const end = source.indexOf("$$", i + 2);
      if (end !== -1 && end > i + 2) {
        flush();
        segments.push({ type: "block", tex: source.slice(i + 2, end), raw: source.slice(i, end + 2) });
        i = end + 2;
        continue;
      }
    }
    if (source.startsWith("\\[", i)) {
      const end = source.indexOf("\\]", i + 2);
      if (end !== -1 && end > i + 2) {
        flush();
        segments.push({ type: "block", tex: source.slice(i + 2, end), raw: source.slice(i, end + 2) });
        i = end + 2;
        continue;
      }
    }
    if (source[i] === "$" && source[i + 1] !== "$") {
      const prev = i > 0 ? source[i - 1] : "";
      if (prev !== "\\" && source[i + 1] !== undefined && !/\s/.test(source[i + 1])) {
        const end = findInlineEnd(source, i + 1);
        if (end !== -1 && end > i + 1) {
          flush();
          segments.push({ type: "inline", tex: source.slice(i + 1, end), raw: source.slice(i, end + 1) });
          i = end + 1;
          continue;
        }
      }
    }
    if (source.startsWith("\\(", i)) {
      const end = source.indexOf("\\)", i + 2);
      if (end !== -1 && end > i + 2) {
        flush();
        segments.push({ type: "inline", tex: source.slice(i + 2, end), raw: source.slice(i, end + 2) });
        i = end + 2;
        continue;
      }
    }
    buffer += source[i];
    i += 1;
  }
  flush();
  return segments;
}

// 是否含可解析的公式片段（无公式时调用方走同步文本，避免无谓异步）。
export function hasMath(text) {
  return parseMathSegments(text).some((seg) => seg.type !== "text");
}

// 同步填充辅助：先以纯文本回退，再异步替换为渲染结果；开关关闭时始终显示原始 TeX。
export function fillRichText(container, text) {
  const source = String(text == null ? "" : text);
  if (!R16_VENDORED_MATH_ENABLED || !hasMath(source)) {
    container.textContent = source;
    return container;
  }
  container.textContent = source;
  renderRichText(source)
    .then((fragment) => {
      if (fragment) container.replaceChildren(fragment);
    })
    .catch(() => {});
  return container;
}

let katexPromise = null;
let cssInjected = false;

function ensureAssets() {
  if (!cssInjected && typeof document !== "undefined") {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = "/vendor/katex/katex.css";
    document.head.appendChild(link);
    cssInjected = true;
  }
  if (!katexPromise) {
    katexPromise = import("/vendor/katex/katex.mjs").then((mod) => mod.default || mod);
  }
  return katexPromise;
}

function copyTex(tex) {
  const value = String(tex == null ? "" : tex);
  const fallbackCopy = () => {
    const area = document.createElement("textarea");
    area.value = value;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (error) {
      ok = false;
    }
    document.body.removeChild(area);
    return ok;
  };
  if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    return navigator.clipboard.writeText(value).then(
      () => true,
      () => fallbackCopy()
    );
  }
  return Promise.resolve(fallbackCopy());
}

function flashCopied(button, label) {
  const base = label || "复制 TeX";
  return copyTex(button.dataset.tex || "").then((ok) => {
    button.textContent = ok ? "已复制" : "请手动复制";
    window.setTimeout(() => {
      button.textContent = base;
    }, 1500);
  });
}

function fallback(tex) {
  const wrap = document.createElement("span");
  wrap.className = "math-fallback";
  wrap.appendChild(document.createTextNode(tex));
  const note = document.createElement("span");
  note.className = "math-fallback-note";
  note.textContent = "公式渲染不可用";
  wrap.appendChild(note);
  const button = document.createElement("button");
  button.type = "button";
  button.className = "math-copy";
  button.textContent = "复制 TeX";
  button.dataset.tex = tex;
  button.addEventListener("click", () => flashCopied(button));
  wrap.appendChild(button);
  return wrap;
}

// 将含 $...$/$$...$$ 的文本渲染为 DocumentFragment（KaTeX 本地渲染，失败回退源码）。
export async function renderRichText(text, loadLibrary = ensureAssets) {
  const fragment =
    typeof document !== "undefined" ? document.createDocumentFragment() : null;
  const segments = parseMathSegments(text);
  if (R16_VENDORED_MATH_ENABLED && segments.some((seg) => seg.type !== "text")) {
    let katex = null;
    try {
      katex = await loadLibrary();
    } catch (error) {
      katex = null;
    }
    let rendered = 0;
    for (const seg of segments) {
      if (seg.type === "text") {
        fragment.appendChild(document.createTextNode(seg.text));
        continue;
      }
      const displayMode = seg.type === "block";
      let html = null;
      if (katex && typeof katex.renderToString === "function") {
        try {
          html = katex.renderToString(seg.tex, {
            displayMode,
            throwOnError: true,
            trust: false,
            strict: "ignore",
            output: "html",
          });
        } catch (error) {
          html = null;
        }
      }
      if (html) {
        const span = document.createElement(displayMode ? "div" : "span");
        span.className = displayMode ? "math-block" : "math-inline";
        span.dataset.tex = seg.tex;
        span.tabIndex = 0;
        span.title = seg.tex;
        span.setAttribute("aria-label", "公式：" + seg.tex + "（回车复制 TeX）");
        span.addEventListener("click", () => flashCopied(span, ""));
        span.addEventListener("keydown", (event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            flashCopied(span, "");
          }
        });
        const doc = new DOMParser().parseFromString(html, "text/html");
        for (const child of Array.from(doc.body.childNodes)) {
          span.appendChild(document.importNode(child, true));
        }
        fragment.appendChild(span);
      } else {
        fragment.appendChild(fallback(seg.raw));
      }
      rendered += 1;
      if (rendered % 4 === 0) {
        // 分批让出主线程，避免长文本中的多条公式同步渲染阻塞输入。
        // eslint-disable-next-line no-await-in-loop
        await new Promise((resolve) => setTimeout(resolve, 0));
      }
    }
    return fragment;
  }
  for (const seg of segments) {
    fragment.appendChild(
      document.createTextNode(seg.type === "text" ? seg.text : seg.raw)
    );
  }
  return fragment;
}
