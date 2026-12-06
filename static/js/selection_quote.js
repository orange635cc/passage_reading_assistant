// r16 3.1 选区引用纯函数（零 DOM / 零网络 / 零 storage）。
// 长度与截断口径对齐 core/anchor.MAX_QUOTE_CHARS=200。

export const R16_SELECTION_QUOTE_ENABLED = true;
export const MAX_QUOTE_CHARS = 200;
export const MAX_QUOTES = 3;
export const MAX_TOTAL_CHARS = 800;
const SENTENCE_MARKS = "。！？；.!?;";

export function normalizeSelection(text) {
  return String(text == null ? "" : text)
    .replace(/\s+/g, " ")
    .trim();
}

// 超限从 limit 向前找句界，找不到硬截（与后端 _truncate 同口径）。
export function truncateAtSentence(text, limit = MAX_QUOTE_CHARS) {
  const value = normalizeSelection(text);
  if (value.length <= limit) return value;
  for (let index = limit; index > Math.max(0, limit - 40); index -= 1) {
    if (SENTENCE_MARKS.includes(value[index - 1])) {
      return value.slice(0, index);
    }
  }
  return value.slice(0, limit);
}

export function buildSelectionQuote(input) {
  const source = input || {};
  const paperId = source.paperId;
  const page = source.page;
  if (!paperId) return null;
  if (!Number.isInteger(page) || page < 1) return null;
  const quote = truncateAtSentence(source.text);
  if (!quote) return null;
  const para = Number.isInteger(source.para) && source.para >= 1 ? source.para : null;
  return {
    paper_id: paperId,
    page,
    para,
    quote,
    label: source.label || "",
    source: "selection",
  };
}

// 合并引用：单条 ≤200、最多 3 条、累计 ≤800；返回 {ok,quotes} 或 {ok:false,reason}。
export function mergeQuotes(existing, next) {
  const list = Array.isArray(existing) ? existing.slice() : [];
  const candidate = next && next.quote ? next : null;
  const quote = candidate ? normalizeSelection(candidate.quote) : "";
  if (!quote) return { ok: false, reason: "empty" };
  if (quote.length > MAX_QUOTE_CHARS) return { ok: false, reason: "quote_too_long" };
  if (list.length >= MAX_QUOTES) return { ok: false, reason: "too_many" };
  const total =
    list.reduce((sum, item) => sum + normalizeSelection(item && item.quote).length, 0) +
    quote.length;
  if (total > MAX_TOTAL_CHARS) return { ok: false, reason: "total_too_long" };
  return { ok: true, quotes: list.concat([Object.assign({}, candidate, { quote })]) };
}