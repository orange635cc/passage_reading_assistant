// r15 组3：结果引用构造与导航命令（纯函数，零 DOM / 网络 / 存储）
// 目的：把「自然语言速读/比较」的成功结果收口为统一 ResultRef，
// 由 workspace.openResult 驱动功能区切换与定位；不内联正文。
export const NATURAL_SKILL_NAV_ENABLED = true;

function _obj(value) {
  return value && typeof value === "object" ? value : null;
}

// 同步响应 → ResultRef；无可用定位返回 null
export function resultRefFromResponse(route, data) {
  const payload = _obj(data);
  if (!payload) return null;
  const result = _obj(payload.result) || {};
  if (route === "speed_read") {
    const header = _obj(result.header) || {};
    const paperId = header.paper_id || null;
    const cardId = payload.result_id || result.card_id || null;
    if (!paperId && !cardId) return null;
    return { type: "card", paperId, cardId };
  }
  if (route === "comparison") {
    const tableId = result.table_id || payload.result_id || null;
    if (!tableId) return null;
    return { type: "table", tableId };
  }
  if (route === "rag_qa" && (result.record_id || payload.result_id || Array.isArray(result.points) || Array.isArray(result.groups))) {
    return { type: "qa", recordId: result.record_id || payload.result_id || null };
  }
  if (route === "metadata_query" && payload.result) return { type: "meta" };
  return null;
}

// 任务终态 → ResultRef；card 缺 paper_id 时用 fallback 回退
export function resultRefFromTask(route, task, fallback) {
  const record = _obj(task) || {};
  const result = _obj(record.result) || {};
  const hint = _obj(fallback) || {};
  if (route === "card") {
    const paperId = record.paper_id || hint.paperId || null;
    const cardId = result.card_id || record.result_id || null;
    if (!paperId) return null;
    return { type: "card", paperId, cardId };
  }
  if (route === "compare") {
    const tableId = result.table_id || record.result_id || null;
    if (!tableId) return null;
    return { type: "table", tableId };
  }
  return null;
}

// 历史 trace → ResultRef；无 result_ref 返回 null（供旧 task.result 回退）
export function resultRefFromTrace(trace) {
  const record = _obj(trace);
  if (!record) return null;
  return record.result_ref || null;
}

// ResultRef → 工作区命令 { tab, viewing }；未知类型返回 null
export function commandForRef(ref) {
  const value = _obj(ref);
  if (!value) return null;
  if (value.type === "card" && value.paperId) {
    return { tab: "card", viewing: { card: value.paperId } };
  }
  if (value.type === "table" && value.tableId) {
    return { tab: "compare", viewing: { table: value.tableId } };
  }
  if (value.type === "qa") return { tab: "qa", viewing: {} };
  if (value.type === "meta") return { tab: "meta", viewing: {} };
  return null;
}

// 防抖键：同一引用稳定，异类型/异目标不同；无命令返回空串
export function commandKey(ref) {
  const cmd = commandForRef(ref);
  if (!cmd) return "";
  return cmd.tab + "|" + JSON.stringify(cmd.viewing) + (ref.recordId ? "|" + ref.recordId : "");
}
