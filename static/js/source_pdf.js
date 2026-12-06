// r16 2.2 PDF.js 本地渲染、自建文本层与锚点高亮层（AR-77 / AR-78 / AP-24）。
// 资源全部来自 /vendor/pdfjs/*，无 CDN、无运行时 npm；翻页/缩放只重绘 canvas，不重新 fetch。
import { el } from "./dom.js";
import { ApiError } from "./api.js";
import { buildTextMap, findQuoteRange, rangeToItemIndexes } from "./anchor_map.js";

export const R16_SOURCE_PDF_ENABLED = true;

const PDF_MODULE_URL = "/vendor/pdfjs/pdf.min.mjs";
const WORKER_URL = "/vendor/pdfjs/pdf.worker.min.mjs";
const CMAP_URL = "/vendor/pdfjs/cmaps/";
const STANDARD_FONTS_URL = "/vendor/pdfjs/standard_fonts/";
const WASM_URL = "/vendor/pdfjs/wasm/";
const MAX_PAGE_CACHE = 3;
const MIN_SCALE = 0.25;
const MAX_SCALE = 3;

let pdfjsLib = null;
let pdfDoc = null;
let docUrl = null;
let docPromise = null;
let documentVersion = 0;
const pageCache = new Map();
const renderVersions = new WeakMap();

async function loadPdfJs() {
  if (pdfjsLib) return pdfjsLib;
  const namespace = await import(PDF_MODULE_URL);
  namespace.GlobalWorkerOptions.workerSrc = WORKER_URL;
  pdfjsLib = namespace;
  return pdfjsLib;
}

function touchCache(key, value) {
  if (pageCache.has(key)) pageCache.delete(key);
  pageCache.set(key, value);
  while (pageCache.size > MAX_PAGE_CACHE) {
    const oldest = pageCache.keys().next().value;
    pageCache.delete(oldest);
  }
}

// 加载失败后探测 404：区分「原文未保存（历史批次）」与其它加载错误。
async function probeMissing(url) {
  try {
    const response = await fetch(url, { method: "HEAD" });
    return response.status === 404;
  } catch (_error) {
    return false;
  }
}

export async function ensureDocument(url, loadLibrary = loadPdfJs) {
  if (!R16_SOURCE_PDF_ENABLED) throw new Error("R16_SOURCE_PDF_ENABLED=false");
  if (pdfDoc && docUrl === url) return pdfDoc;
  if (docPromise && docUrl === url) return docPromise;
  const version = ++documentVersion;
  pdfDoc = null;
  pageCache.clear();
  docUrl = url;
  const pending = (async () => {
    const lib = await loadLibrary();
    const task = lib.getDocument({
      url: url,
      cMapUrl: CMAP_URL,
      cMapPacked: true,
      standardFontDataUrl: STANDARD_FONTS_URL,
      wasmUrl: WASM_URL,
      isEvalSupported: false,
    });
    const doc = await task.promise;
    if (version !== documentVersion) {
      if (typeof doc.destroy === "function") await doc.destroy();
      throw new Error("PDF 加载已取消");
    }
    pdfDoc = doc;
    return doc;
  })();
  docPromise = pending;
  try {
    return await pending;
  } catch (error) {
    if (version !== documentVersion) throw error;
    docPromise = null;
    pdfDoc = null;
    if (await probeMissing(url)) {
      throw new ApiError("E_NOT_FOUND");
    }
    throw error;
  }
}

export function currentDocument() {
  return pdfDoc;
}

export function hasDocument() {
  return Boolean(pdfDoc);
}

export function resetDocument() {
  documentVersion += 1;
  pdfDoc = null;
  docUrl = null;
  docPromise = null;
  pageCache.clear();
}

export function clampPage(pageNo, numPages) {
  const total = Number.isInteger(numPages) && numPages > 0 ? numPages : 1;
  if (!Number.isInteger(pageNo)) return 1;
  return Math.min(total, Math.max(1, pageNo));
}

export function clampScale(scale) {
  const value = Number(scale);
  if (!Number.isFinite(value)) return 1;
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, value));
}

async function loadPage(pageNo) {
  if (!pdfDoc) throw new Error("PDF 尚未加载");
  const key = docUrl + "#" + pageNo;
  if (pageCache.has(key)) return pageCache.get(key);
  const page = await pdfDoc.getPage(pageNo);
  const textContent = await page.getTextContent();
  const entry = { page, textContent };
  touchCache(key, entry);
  return entry;
}

function transformItem(lib, viewport, item) {
  const transform = item && item.transform;
  if (!transform) return null;
  if (lib && lib.Util && typeof lib.Util.transform === "function") {
    const [a, b, c, d, e, f] = lib.Util.transform(viewport.transform, transform);
    return { left: e, top: f, fontHeight: Math.hypot(c, d), left2: a, top2: b };
  }
  return null;
}

function buildTextLayer(lib, viewport, textContent) {
  const layer = el("div", { class: "source-text-layer" });
  const spans = [];
  const measure = document.createElement("canvas").getContext("2d");
  (textContent.items || []).forEach((item, itemIndex) => {
    const str = String(item && item.str ? item.str : "");
    if (!str) return;
    const span = el("span", { class: "source-text-item" });
    span.textContent = str;
    span.dataset.itemIndex = String(itemIndex);
    const box = transformItem(lib, viewport, item);
    if (box) {
      span.style.left = box.left + "px";
      span.style.top = box.top - box.fontHeight + "px";
      span.style.fontSize = box.fontHeight + "px";
      const family = (textContent.styles && textContent.styles[item.fontName] || {}).fontFamily || "sans-serif";
      span.style.fontFamily = family;
      span.style.transformOrigin = "0 0";
      measure.font = box.fontHeight + "px " + family;
      const naturalWidth = measure.measureText(str).width;
      const targetWidth = Math.abs(item.width || 0) * viewport.scale;
      if (naturalWidth && targetWidth) span.style.transform = "scaleX(" + targetWidth / naturalWidth + ")";
    }
    layer.appendChild(span);
    spans.push(span);
  });
  return { layer, spans };
}

// 渲染单页：返回句柄供高亮与状态判断；container 为页面滚动容器。
export async function renderPage(container, pageNo, options = {}) {
  if (!R16_SOURCE_PDF_ENABLED) throw new Error("R16_SOURCE_PDF_ENABLED=false");
  if (!pdfDoc) throw new Error("PDF 尚未加载");
  const document = pdfDoc;
  const token = {};
  renderVersions.set(container, token);
  const scale = clampScale(options.scale);
  const target = clampPage(pageNo, pdfDoc.numPages);
  const entry = await loadPage(target);
  const viewport = entry.page.getViewport({ scale });

  const wrap = el("div", { class: "source-page" });
  wrap.style.width = viewport.width + "px";
  wrap.style.height = viewport.height + "px";

  const canvas = el("canvas", { class: "source-canvas" });
  canvas.width = Math.floor(viewport.width);
  canvas.height = Math.floor(viewport.height);
  const context = canvas.getContext("2d");
  await entry.page.render({ canvasContext: context, viewport: viewport, intent: "display" })
    .promise;
  if (document !== pdfDoc || renderVersions.get(container) !== token) throw new Error("PDF 渲染已取消");

  const built = buildTextLayer(pdfjsLib, viewport, entry.textContent);
  const textMap = buildTextMap(entry.textContent.items);
  wrap.appendChild(canvas);
  wrap.appendChild(built.layer);
  container.replaceChildren(wrap);

  return {
    pageNo: target,
    numPages: pdfDoc.numPages,
    scale: scale,
    viewport: viewport,
    page: entry.page,
    wrap: wrap,
    textLayer: built.layer,
    spans: built.spans,
    textMap: textMap,
    hasText: Boolean(textMap.text),
  };
}

// 计算摘录区间（供定位与高亮共用）；返回 null 表示该页文本层未命中。
export function locateQuote(handle, quote) {
  if (!handle || !handle.textMap) return null;
  const range = findQuoteRange(handle.textMap.text, quote);
  if (!range) return null;
  return { range: range, itemIndexes: rangeToItemIndexes(handle.textMap, range) };
}

export function clearHighlight(handle) {
  if (!handle || !handle.wrap) return;
  handle.wrap.querySelectorAll(".source-hl").forEach((node) => node.remove());
  handle.spans.forEach((span) => span.classList.remove("is-anchor"));
}

// 在页面容器上叠加 .source-hl（半透明黄底、不写 PDF、不生成批注）。
export function paintHighlight(handle, itemIndexes) {
  clearHighlight(handle);
  if (!handle || !handle.wrap) return 0;
  const wrapRect = handle.wrap.getBoundingClientRect();
  let painted = 0;
  let firstRect = null;
  (itemIndexes || []).forEach((itemIndex) => {
    const span = handle.textLayer.querySelector('[data-item-index="' + itemIndex + '"]');
    if (!span) return;
    span.classList.add("is-anchor");
    const rect = span.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    if (!firstRect) firstRect = rect;
    const overlay = el("div", { class: "source-hl", "aria-hidden": "true" });
    overlay.style.left = rect.left - wrapRect.left + "px";
    overlay.style.top = rect.top - wrapRect.top + "px";
    overlay.style.width = rect.width + "px";
    overlay.style.height = rect.height + "px";
    handle.wrap.appendChild(overlay);
    painted += 1;
  });
  const viewport = handle.wrap.parentElement;
  if (firstRect && viewport && typeof viewport.scrollTo === "function") {
    const bounds = viewport.getBoundingClientRect();
    viewport.scrollTo({
      top: Math.max(0, viewport.scrollTop + firstRect.top - bounds.top - viewport.clientHeight * 0.35),
      left: Math.max(0, viewport.scrollLeft + Math.min(0, firstRect.left - bounds.left)),
      behavior: "auto",
    });
  }
  return painted;
}
