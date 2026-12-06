// r16 2.1 锚点 → PDF.js 文本层映射纯函数（零 DOM / 零网络 / 零 storage）。
// 归一化口径对齐 core/anchor._match_key（去空白），保证自然语言结果与 PDF 文本层可比。

export function normalizeForMatch(text) {
  return String(text == null ? "" : text)
    .replace(/\s+/g, " ")
    .trim();
}

function matchKey(text) {
  return String(text == null ? "" : text).normalize("NFKC")
    .replace(/\u00ad/g, "").replace(/-\s*[\r\n]+\s*/g, "").replace(/\s+/g, "");
}

// 在单页归一化文本中定位摘录；多处命中取首个；找不到返回 null；不跨页、不做模糊拆词。
export function findQuoteRange(pageText, quote) {
  const hay = matchKey(pageText);
  const needle = matchKey(quote).replace(/([A-Za-z])-$/, "$1");
  if (!needle) return null;
  const index = hay.indexOf(needle);
  if (index < 0) return null;
  return { start: index, end: index + needle.length };
}

// 按 getTextContent().items 顺序拼接，记录归一化字符区间到来源 item 的映射。
export function buildTextMap(items) {
  const list = Array.isArray(items) ? items : [];
  let text = "";
  const entries = [];
  list.forEach((item, itemIndex) => {
    const str = String((item && item.str) || "");
    const previous = list[itemIndex - 1];
    if (previous && previous.hasEOL && text.endsWith("-") && /^[A-Za-z]/.test(str)) {
      text = text.slice(0, -1);
      if (entries.length) entries[entries.length - 1].end = text.length;
    }
    const key = matchKey(str);
    if (!key) return;
    const start = text.length;
    text += key;
    entries.push({ itemIndex, start, end: text.length });
  });
  return { text, entries };
}

// 将归一化区间映射为来源 item 序号列表（用于在文本层 span 上叠加高亮）。
export function rangeToItemIndexes(textMap, range) {
  if (!textMap || !range) return [];
  const start = range.start;
  const end = range.end;
  const result = [];
  (textMap.entries || []).forEach((entry) => {
    if (entry.end > start && entry.start < end) {
      result.push(entry.itemIndex);
    }
  });
  return result;
}

// 浏览器侧：合并同行矩形（测试环境无 DOM，返回空数组）。
export function rangeToRects(range) {
  if (!range || typeof range.getClientRects !== "function") return [];
  const rects = Array.from(range.getClientRects());
  const merged = [];
  rects.forEach((rect) => {
    const last = merged[merged.length - 1];
    if (last && Math.abs(last.top - rect.top) < 2) {
      last.width = Math.max(last.right, rect.right) - Math.min(last.left, rect.left);
    } else {
      merged.push({ top: rect.top, left: rect.left, width: rect.width, height: rect.height, right: rect.right });
    }
  });
  return merged;
}
