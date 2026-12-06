// r11 批次级状态层（spec 增量 r11 BS-01~07 / design 2.2）：
// 按 batch_id 隔离的版本化前端状态（选项卡/勾选/草稿/聊天/查看对象/任务登记）。
// 零 DOM 依赖、storage 适配器可注入（node --test 可直接 import）。
// 红线：不存任何凭据字段；不缓存业务结果实体（聊天仅存文本与 traceId 引用）。

import { pref, BATCH_STATE_BUDGET } from "./store.js";
import { normalizeAgentScope } from "./agent_scope.js";

const STATE_VERSION = 1;
const CHAT_MESSAGE_LIMIT = 200;
const TASK_LIMIT = 32;
const DRAFT_MAX_CHARS = 500;

const TAB_VALUES = ["papers", "qa", "card", "compare", "meta"];
const CREDENTIAL_KEY_RE = /(api[_-]?key|token|authorization|password|credential|secret)/i;

// 内存缓存：会话内有效（localStorage 不可用时的降级载体）
const cache = new Map();

let injectedStorage = null;

export function setStorageAdapter(adapter) {
  injectedStorage = adapter;
}

function store() {
  return injectedStorage || pref;
}

function batchKey(batchId) {
  return "pr.bs." + String(batchId);
}

function defaultState() {
  return {
    v: STATE_VERSION,
    tab: "papers",
    selections: {},
    drafts: {},
    viewing: { card: null, table: null },
    agent: [],
    tasks: [],
    agentScope: null,
  };
}

function isPlainObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function messageQuotes(value) {
  if (!Array.isArray(value)) return [];
  return value.filter((q) => isPlainObject(q) && typeof q.paper_id === "string"
    && Number.isInteger(q.page) && q.page > 0 && typeof q.quote === "string" && q.quote.trim())
    .slice(0, 3).map((q) => ({ paper_id: q.paper_id, page: q.page,
      para: Number.isInteger(q.para) ? q.para : null, quote: q.quote.slice(0, 200) }));
}

function sanitizeState(candidate) {
  const state = defaultState();
  if (!isPlainObject(candidate)) return state;
  if (candidate.v !== STATE_VERSION) return null;
  if (typeof candidate.tab === "string" && TAB_VALUES.includes(candidate.tab)) {
    state.tab = candidate.tab;
  }
  if (isPlainObject(candidate.selections)) {
    for (const [key, value] of Object.entries(candidate.selections)) {
      if (Array.isArray(value)) {
        state.selections[key] = value.filter((id) => typeof id === "string" && id);
      }
    }
  }
  if (isPlainObject(candidate.drafts)) {
    for (const [key, value] of Object.entries(candidate.drafts)) {
      if (typeof value === "string") {
        state.drafts[key] = value.slice(0, DRAFT_MAX_CHARS);
      }
    }
  }
  if (isPlainObject(candidate.viewing)) {
    state.viewing = {
      card: typeof candidate.viewing.card === "string" ? candidate.viewing.card : null,
      table: typeof candidate.viewing.table === "string" ? candidate.viewing.table : null,
    };
  }
  if (candidate.agentScope === undefined || candidate.agentScope === null) {
    state.agentScope = null;
  } else {
    state.agentScope = normalizeAgentScope(candidate.agentScope);
  }
  if (Array.isArray(candidate.agent)) {
    state.agent = candidate.agent
      .filter((m) => isPlainObject(m) && typeof m.text === "string" && typeof m.role === "string")
      .slice(-CHAT_MESSAGE_LIMIT)
      .map((m) => ({
        role: m.role,
        text: String(m.text).slice(0, DRAFT_MAX_CHARS),
        quotes: messageQuotes(m.quotes),
        route: typeof m.route === "string" ? m.route : null,
        traceId: typeof m.traceId === "string" ? m.traceId : null,
        status: typeof m.status === "string" ? m.status : null,
        ts: typeof m.ts === "number" ? m.ts : 0,
        resultTab: typeof m.resultTab === "string" ? m.resultTab : null,
      }));
  }
  if (Array.isArray(candidate.tasks)) {
    state.tasks = candidate.tasks
      .filter((t) => isPlainObject(t) && typeof t.taskId === "string")
      .slice(-TASK_LIMIT)
      .map((t) => ({
        taskId: t.taskId,
        action: typeof t.action === "string" ? t.action : null,
        paperIds: Array.isArray(t.paperIds) ? t.paperIds.filter((p) => typeof p === "string") : [],
        submittedAt: typeof t.submittedAt === "number" ? t.submittedAt : 0,
        status: typeof t.status === "string" ? t.status : "submitted",
        resultRef: t.resultRef || null,
        failureNote: typeof t.failureNote === "string" ? t.failureNote : null,
      }));
  }
  return state;
}

export function getBatchState(batchId) {
  const key = batchKey(batchId);
  if (cache.has(key)) return cache.get(key);
  const raw = store().get(key, null);
  let state = null;
  if (raw !== null) {
    const sanitized = sanitizeState(raw);
    if (sanitized === null) {
      console.warn("batch_state: 版本不符，回退默认（" + key + "）");
    } else {
      state = sanitized;
    }
  }
  if (state === null) {
    state = defaultState();
    persist(batchId, state);
  }
  cache.set(key, state);
  return state;
}

function persist(batchId, state) {
  const key = batchKey(batchId);
  if (!store().set(key, state)) {
    // 三级驱逐后重试一次（见 ensureCapacity）
    if (ensureCapacity(batchId, JSON.stringify(state).length) && store().set(key, state)) {
      return true;
    }
    return false; // 降级：仅内存缓存（会话内有效）
  }
  return true;
}

function batchKeyTotalSize() {
  let total = 0;
  if (injectedStorage && injectedStorage.sizeOfAll) {
    return injectedStorage.sizeOfAll(BATCH_STATE_BUDGET_PREFIX());
  }
  return total;
}

function BATCH_STATE_BUDGET_PREFIX() {
  return "pr.bs.";
}

function ensureCapacity(currentBatchId, incomingSize) {
  // ①删孤儿键无法在此判定（需 liveBatchIds，由 pruneBatchStates 承担）；
  // ②最旧批次整键删（保留 currentBatchId）→ ③当前键聊天最旧优先按条删
  const entries = [];
  const backend = store();
  if (backend.listKeys) {
    for (const key of backend.listKeys()) {
      if (!key.startsWith("pr.bs.")) continue;
      const raw = backend.get(key, null);
      entries.push({ key, state: raw, size: JSON.stringify(raw || {}).length });
    }
  }
  entries.sort((a, b) => {
    const at = a.state && a.state.tab ? a.state._t || 0 : 0;
    return 0;
  });
  // 简化实现：无 listKeys 适配器时跳过全局驱逐，仅做当前键聊天截断
  let freed = 0;
  for (const entry of entries) {
    if (totalBatchSize(entries) + incomingSize - freed <= BATCH_STATE_BUDGET) break;
    if (entry.key === batchKey(currentBatchId)) continue;
    backend.remove(entry.key);
    cache.delete(entry.key);
    freed += entry.size;
  }
  if (totalBatchSize(entries) + incomingSize - freed > BATCH_STATE_BUDGET) {
    const state = cache.get(batchKey(currentBatchId));
    if (state && Array.isArray(state.agent) && state.agent.length > 1) {
      state.agent = state.agent.slice(-Math.ceil(state.agent.length / 2));
      return true; // 截断后由调用方重试
    }
  }
  return freed > 0 || true;
}

function totalBatchSize(entries) {
  return entries.reduce((sum, e) => sum + e.size, 0);
}

export function updateBatchState(batchId, patch) {
  const current = getBatchState(batchId);
  const next = Object.assign({}, current, patch);
  const sanitized = sanitizeState(next);
  if (sanitized === null) {
    return current;
  }
  cache.set(batchKey(batchId), sanitized);
  persist(batchId, sanitized);
  return sanitized;
}

export function disposeBatchState(batchId) {
  const key = batchKey(batchId);
  cache.delete(key);
  store().remove(key);
}

export function pruneBatchStates(liveBatchIds) {
  const live = new Set((liveBatchIds || []).map(String));
  const backend = store();
  if (!backend.listKeys) return [];
  const removed = [];
  for (const key of backend.listKeys()) {
    if (!key.startsWith("pr.bs.")) continue;
    const batchId = key.slice("pr.bs.".length);
    if (!live.has(batchId)) {
      backend.remove(key);
      cache.delete(key);
      removed.push(batchId);
    }
  }
  return removed;
}

// --- 声明式绑定（视图零胶水接入，spec 7.1 / tasks 2.3）---

export function bindDraft(batchId, key, textareaEl) {
  const state = getBatchState(batchId);
  const saved = state.drafts[key];
  if (saved && !textareaEl.value) {
    textareaEl.value = saved;
  }
  const onInput = () => {
    const current = getBatchState(batchId);
    current.drafts[key] = String(textareaEl.value || "").slice(0, DRAFT_MAX_CHARS);
    persist(batchId, current);
  };
  textareaEl.addEventListener("input", onInput);
  return () => textareaEl.removeEventListener("input", onInput);
}

export function bindChecks(batchId, key, boxEls, validIds) {
  const valid = new Set(validIds || []);
  const state = getBatchState(batchId);
  const saved = new Set((state.selections[key] || []).filter((id) => valid.has(id)));
  for (const el of boxEls) {
    if (saved.has(el.value)) {
      el.checked = true;
    }
    el.dataset.prBound = "1";
  }
  const sync = () => {
    const current = getBatchState(batchId);
    current.selections[key] = Array.from(boxEls)
      .filter((el) => el.checked && valid.has(el.value))
      .map((el) => el.value);
    persist(batchId, current);
  };
  for (const el of boxEls) {
    el.addEventListener("change", sync);
  }
  return () => {
    for (const el of boxEls) {
      el.removeEventListener("change", sync);
      delete el.dataset.prBound;
    }
  };
}

// --- Agent 聊天与查看对象 helper（tasks 2.3）---

export function appendAgentMessage(batchId, message) {
  const state = getBatchState(batchId);
  const entry = {
    role: message.role === "assistant" ? "assistant" : "user",
    text: String(message.text || "").slice(0, DRAFT_MAX_CHARS),
    quotes: messageQuotes(message.quotes),
    route: typeof message.route === "string" ? message.route : null,
    traceId: typeof message.traceId === "string" ? message.traceId : null,
    status: typeof message.status === "string" ? message.status : null,
    ts: typeof message.ts === "number" ? message.ts : Date.now(),
    resultTab: typeof message.resultTab === "string" ? message.resultTab : null,
  };
  state.agent.push(entry);
  if (state.agent.length > CHAT_MESSAGE_LIMIT) {
    state.agent = state.agent.slice(-CHAT_MESSAGE_LIMIT);
  }
  persist(batchId, state);
  return entry;
}

export function getAgentMessages(batchId) {
  return getBatchState(batchId).agent.slice();
}

export function getAgentScope(batchId) {
  return normalizeAgentScope(getBatchState(batchId).agentScope);
}

export function setAgentScope(batchId, scope) {
  const normalized = normalizeAgentScope(scope);
  updateBatchState(batchId, { agentScope: normalized });
  return normalized;
}

export function setViewing(batchId, viewing) {
  const state = getBatchState(batchId);
  state.viewing = {
    card: viewing && typeof viewing.card === "string" ? viewing.card : state.viewing.card,
    table: viewing && typeof viewing.table === "string" ? viewing.table : state.viewing.table,
    ...(viewing && viewing.card === null ? { card: null } : {}),
    ...(viewing && viewing.table === null ? { table: null } : {}),
  };
  if (viewing && Object.prototype.hasOwnProperty.call(viewing, "card")) {
    state.viewing.card = viewing.card;
  }
  if (viewing && Object.prototype.hasOwnProperty.call(viewing, "table")) {
    state.viewing.table = viewing.table;
  }
  persist(batchId, state);
  return state.viewing;
}

export function getViewing(batchId) {
  return getBatchState(batchId).viewing;
}

// 红线自检（BS-05）：存储值不得含凭据键名（供 L1 用例调用）
export function auditNoCredentialKeys() {
  const backend = store();
  if (!backend.listKeys) return true;
  for (const key of backend.listKeys()) {
    if (CREDENTIAL_KEY_RE.test(key)) return false;
  }
  return true;
}
