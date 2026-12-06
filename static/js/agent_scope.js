// r13 Agent 论文范围纯函数（spec AR-45/46、design 3.1.3-A）：
// 无 DOM、无 storage、无 fetch；三态：null=未启用 / []=已清空 / 非空=已启用。

export function normalizeAgentScope(raw) {
  if (raw === null || raw === undefined) return null;
  if (!Array.isArray(raw)) return null;
  const seen = new Set();
  const out = [];
  for (const item of raw) {
    if (typeof item !== "string") continue;
    const id = item.trim();
    if (!id || seen.has(id)) continue;
    seen.add(id);
    out.push(id);
  }
  return out;
}

export function computePassiveScope(context) {
  const viewing = context && context.viewing;
  const selections = context && context.selections;
  if (viewing && viewing.card) return [viewing.card];
  if (selections && typeof selections === "object" && !Array.isArray(selections)) {
    if (Array.isArray(selections.compare) && selections.compare.length) {
      return selections.compare.slice();
    }
    if (Array.isArray(selections.qa) && selections.qa.length) {
      return selections.qa.slice();
    }
  }
  if (Array.isArray(selections) && selections.length) {
    return selections.slice();
  }
  return null;
}

function toReadableSet(readableIds) {
  if (!Array.isArray(readableIds)) return null;
  return new Set(readableIds.filter((id) => typeof id === "string" && id));
}

function cleanIds(ids, readableSet) {
  const out = [];
  const seen = new Set();
  if (!Array.isArray(ids)) return out;
  for (const item of ids) {
    if (typeof item !== "string" || !item) continue;
    if (readableSet && !readableSet.has(item)) continue;
    if (seen.has(item)) continue;
    seen.add(item);
    out.push(item);
  }
  return out;
}

export function resolvePaperScope(agentScope, passiveScope, readableIds) {
  const readableSet = toReadableSet(readableIds);
  if (agentScope === null || agentScope === undefined) {
    const ids = cleanIds(passiveScope, readableSet);
    return { mode: "passive", ids: ids.length ? ids : null, stale: [] };
  }
  if (!Array.isArray(agentScope)) {
    return { mode: "empty", ids: null, stale: [], reason: "invalid" };
  }
  const normalized = normalizeAgentScope(agentScope) || [];
  if (agentScope.length === 0) {
    return { mode: "empty", ids: null, stale: [], reason: "cleared" };
  }
  const cleaned = cleanIds(normalized, readableSet);
  const stale = readableSet ? normalized.filter((id) => !readableSet.has(id)) : [];
  if (!cleaned.length) {
    return { mode: "empty", ids: null, stale, reason: "all_stale" };
  }
  return { mode: "manual", ids: cleaned, stale };
}

export function pruneAgentScope(agentScope, readableIds) {
  if (agentScope === null || agentScope === undefined) {
    return { scope: null, removed: [] };
  }
  const normalized = normalizeAgentScope(agentScope);
  if (normalized === null) return { scope: null, removed: [] };
  const readableSet = toReadableSet(readableIds);
  if (!readableSet) return { scope: normalized.slice(), removed: [] };
  const kept = [];
  const removed = [];
  for (const id of normalized) {
    if (readableSet.has(id)) kept.push(id);
    else removed.push(id);
  }
  return { scope: kept, removed };
}