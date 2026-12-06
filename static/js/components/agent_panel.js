// r11 Agent 常驻面板（spec AP-01~08 / design 2.5）：
// 工作空间右侧常驻组件（渲染逻辑迁移自 views/agent.js，行为零改动）。
// 复用 r9 统一编排入口 POST /api/v1/agent（AP-01，无新增端点）；
// 聊天记录经 batch_state 按 batchId 存取（AP-08）；
// 上下文（setContext 固定批次与论文范围）仅用于意图消解（AP-04/05/06）。
import { el } from "../dom.js";
import { get, post, pollTask, describeError } from "../api.js";
import { citationList, citationDetails, citedParagraph } from "./citation.js";
import { toastError } from "./toast.js";
import {
  getAgentMessages,
  appendAgentMessage,
  getAgentScope,
  setAgentScope,
  getBatchState,
  updateBatchState,
} from "../batch_state.js";
import { computePassiveScope, resolvePaperScope, pruneAgentScope } from "../agent_scope.js";
import { deriveSuggestions } from "../agent_suggest.js";
import { fmtStatus } from "../fmt.js";
import { registerTask, hasActiveTask, updateTaskEntry } from "../task_registry.js";
import { resultRefFromResponse, resultRefFromTask } from "../result_nav.js";
import { mergeQuotes, R16_SELECTION_QUOTE_ENABLED } from "../selection_quote.js";
import { fillRichText } from "../math_render.js";
import { deliverAgentResult } from "../agent_delivery.js";

const MAX_TEXT = 500;

const ROUTE_LABELS = {
  rag_qa: "论文问答",
  speed_read: "文献速读",
  comparison: "文献比较",
  metadata_query: "元数据查询",
  rejected: "越界拒答",
  clarification: "确认论文",
};

function modeLabel(mode) {
  if (mode === "model_reading") return "模型阅读论文";
  if (mode === "online_assisted") {
    return "在线辅助（模型归纳，附出处）";
  }
  return "离线规则执行（原文摘录，非模型归纳）";
}

function renderGroups(result, batchId) {
  if (result.mode === "model_reading") {
    return (result.points || []).map((point) => citedParagraph(point.text, point.citations, batchId));
  }
  const nodes = [];
  for (const group of result.groups || []) {
    const points = (group.points || []).map((point) => {
      const pointText = el("div");
      fillRichText(pointText, point.text || "");
      return el("li", { class: "stack" }, [
        pointText,
        citationList(point.citations, batchId),
        citationDetails(point.citations, batchId),
      ]);
    });
    nodes.push(
      el("div", { class: "card" }, [
        el("h3", { text: (group.title || group.paper_id) + " · " + (group.paper_id || "") }),
        el("ul", { class: "stack" }, points),
      ])
    );
  }
  return nodes;
}

function renderMetadata(result) {
  const rows = (result.items || []).map((item) =>
    el("tr", {}, [
      el("td", { text: item.paper_id || "" }),
      el("td", { text: fmtStatus(item.status) }),
      el("td", { text: ((item.meta || {}).authors || []).join("、") || "未识别" }),
      el("td", { text: String((item.meta || {}).year || "未识别") }),
      el("td", { text: (item.meta || {}).venue || "未识别" }),
    ])
  );
  return el("div", { class: "card" }, [
    el("h3", { text: "元数据清单（命中 " + (result.total || 0) + " 条）" }),
    el("table", { class: "table" }, [
      el("thead", {}, [
        el("tr", {}, [
          el("th", { text: "论文" }),
          el("th", { text: "状态" }),
          el("th", { text: "作者" }),
          el("th", { text: "年份" }),
          el("th", { text: "出版物" }),
        ]),
      ]),
      el("tbody", {}, rows),
    ]),
  ]);
}

// r15：技能结果改为一行摘要 + 「查看结果」入口，完整结果由功能区渲染，
// 聊天流不再内联五栏目/对比矩阵（AP-18）。字段统一读 name/items 口径。
function renderResultSummary(data, callbacks) {
  const isCard = data.route === "speed_read";
  const typeLabel = { speed_read: "速读卡", comparison: "对比表", rag_qa: "问答结果", metadata_query: "论文信息" }[data.route] || "结果";
  const result = data.result || {};
  const paperIds = (data.intent && data.intent.paper_ids) || [];
  let scope = "";
  if (isCard) {
    const pid = (result.header || {}).paper_id || paperIds[0];
    scope = pid ? "论文 " + pid : "论文范围待定";
  } else {
    const columns = (result.columns || []).map((column) => column.paper_id);
    const ids = columns.length ? columns : paperIds;
    scope = ids.length ? "论文 " + ids.join("、") : "论文范围待定";
  }
  const ref = resultRefFromResponse(data.route, data);
  const nodes = [
    el("div", { class: "agent-result-summary" }, [
      el("span", {
        class: "small muted",
        text: scope + (data.status === "running" ? " · 正在生成" : data.status === "success" ? " · 已生成" : " · 未完成"),
      }),
    ]),
  ];
  if (ref && callbacks && callbacks.onOpenResult) {
    nodes.push(
      el("button", {
        class: "btn btn-sm btn-primary",
        type: "button",
        text: "查看" + typeLabel,
        onClick: () => callbacks.onOpenResult(ref, data.result),
      })
    );
  }
  return el("div", { class: "card agent-result-summary-card" }, nodes);
}

function failureText(reason) {
  if (reason === "task_timeout") return "生成超时，请重试。";
  if (reason === "version_invalid") return "论文版本已变化，请重新发起任务。";
  if (reason === "tool_failure") return "生成失败，请查看原因或重试。";
  return "生成未完成，请重试。";
}

// 面板内响应渲染（迁移自 renderAgentResponse：追加「查看结果」入口 AP-07）
export function renderAgentResponse(data, batchId, resultSlot, callbacks) {
  const routeLabel = ROUTE_LABELS[data.route] || data.route;
  const nodes = [
    el("div", { class: "card" }, [
      el("h3", { text: routeLabel }),
      el("details", { class: "small muted" }, [
        el("summary", { text: "执行详情" }),
        el("span", { text: "模式：" + modeLabel(data.mode) + " · " }),
        el("span", { text: "状态：" + (data.status || "") + " · " }),
        el("span", { class: "mono", text: data.trace_id || "" }),
      ]),
    ]),
  ];
  if (data.status === "rejected" && data.rejection) {
    nodes.push(el("div", { class: "card notice" }, [el("p", { text: data.rejection.message })]));
  }
  if (data.status === "clarification_needed" && data.clarification) {
    nodes.push(
      el("div", { class: "card notice" }, [
        el("p", { text: data.clarification.message }),
        (data.clarification.candidate_papers || []).length
          ? el("p", {
              class: "small muted",
              text: "候选论文：" + data.clarification.candidate_papers.join("、"),
            })
          : null,
      ])
    );
  }
  if (data.ranking_note) {
    nodes.push(el("div", { class: "card notice" }, [el("p", { text: data.ranking_note })]));
  }
  const result = data.result;
  if (["speed_read", "comparison", "rag_qa", "metadata_query"].includes(data.route)) {
    nodes.push(renderResultSummary(data, callbacks));
  }
  if (data.task_id && data.status === "running") {
    nodes.push(
      el("p", { class: "small muted", text: "生成任务进行中（" + data.task_id + "），完成后自动更新。" })
    );
  }

  // r11 修复（用户实测缺陷）：响应以「追加」进入聊天流——此前对整个
  // logSlot 做 replaceChildren 会清空历史消息（第 2、3 条消息被吞的直接
  // 根因）；现每次响应渲染为独立的 agent-response 容器追加到末尾。
  const wrapper = el("div", { class: "agent-response stack" }, nodes.filter(Boolean));
  resultSlot.appendChild(wrapper);
  resultSlot.scrollTop = resultSlot.scrollHeight;
  return wrapper;
}

export function createAgentPanel({ onNavigateTab, onOpenResult, getRoute, goHome }) {
  let sending = false;
  // 闭包固定的批次上下文（setContext 注入，AP-04/05）
  let context = { batchId: null, topic: null, tab: null, viewing: null, selections: null, papers: null };
  let mounted = false;
  let logSlot = null;
  let inputEl = null;
  let hintEl = null;
  let sendBtn = null;
  let scopeToggleBtn = null;
  let scopePanel = null;
  let scopeListEl = null;
  let scopeCountEl = null;
  let scopeSelectAllBtn = null;
  let scopeClearBtn = null;
  let suggestSlot = null;
  let suggestList = null;
  let suggestCursor = 0;
  let suggestExclude = [];
  let lastSuggestIds = [];
  let pendingQuotes = [];
  let quotesOffline = false;
  let quoteSlot = null;

  const readableIdsOf = (papers) => {
    if (!Array.isArray(papers)) return [];
    return papers
      .filter((paper) => paper && paper.status === "readable")
      .map((paper) => paper.paper_id || paper.paperId || paper.id)
      .filter((id) => typeof id === "string" && id);
  };

  const computeScopeDecision = () => {
    const raw = context.batchId ? getAgentScope(context.batchId) : null;
    return resolvePaperScope(raw, computePassiveScope(context), readableIdsOf(context.papers));
  };

  const scopeHeadText = (decision) => {
    if (decision.mode === "manual") {
      let value = "论文范围以手动勾选为准：" + decision.ids.join("、");
      if (decision.stale.length) {
        value += "（已忽略不可读：" + decision.stale.join("、") + "）";
      }
      return value;
    }
    if (decision.mode === "empty") {
      if (decision.reason === "cleared") {
        return "未限定范围，将结合对话阅读本批论文";
      }
      if (decision.reason === "all_stale") {
        return "所选论文已失效，请重新选择范围";
      }
      return "未限定范围，可直接说论文名称或阅读本批论文";
    }
    return decision.ids
      ? "论文范围：" + decision.ids.join("、") + "（沿用查看/勾选）"
      : "可直接说论文名称，默认阅读本批论文";
  };

  const renderContextHead = () => {
    if (!mounted) return;
    const headSlot = logSlot.parentElement.querySelector(".agent-context");
    if (headSlot) {
      headSlot.replaceChildren(
        el("div", { class: "small muted" }, [
          el("span", { text: "当前批次：" + (context.topic || context.batchId || "—") }),
        ]),
        el("div", { class: "small muted" }, [
          el("span", { text: scopeHeadText(computeScopeDecision()) }),
        ])
      );
    }
  };

  const maybePruneScope = () => {
    if (!mounted || !context.batchId || !Array.isArray(context.papers)) return;
    const current = getAgentScope(context.batchId);
    if (current === null) return;
    const { scope, removed } = pruneAgentScope(current, readableIdsOf(context.papers));
    if (removed.length) {
      setAgentScope(context.batchId, scope);
      if (hintEl) {
        hintEl.textContent = removed.join("、") + " 已失效或不可读，已从范围移除。";
      }
    }
  };

  const scopeToggleLabel = (decision, raw) => {
    if (raw === null || raw === undefined) {
      const n = decision.ids ? decision.ids.length : 0;
      return n ? "论文范围 · 自动（" + n + " 篇）" : "论文范围 · 未启用";
    }
    if (Array.isArray(raw) && raw.length === 0) return "论文范围 · 已清空";
    const n = decision.ids ? decision.ids.length : 0;
    return n ? "论文范围 · 已选 " + n + " 篇" : "论文范围 · 已清空";
  };

  const renderScopePanel = () => {
    if (!mounted || !scopeListEl) return;
    const papers = Array.isArray(context.papers) ? context.papers : [];
    const raw = context.batchId ? getAgentScope(context.batchId) : null;
    const decision = computeScopeDecision();
    const manualSet = new Set(Array.isArray(raw) ? raw : []);
    const readable = readableIdsOf(papers);

    if (scopeToggleBtn) {
      scopeToggleBtn.textContent = scopeToggleLabel(decision, raw);
    }
    if (scopeCountEl) {
      const n = decision.ids ? decision.ids.length : 0;
      scopeCountEl.textContent = "已选 " + n + " 篇";
    }
    if (scopeSelectAllBtn) scopeSelectAllBtn.disabled = readable.length === 0;
    if (scopeClearBtn) scopeClearBtn.disabled = !Array.isArray(raw) || raw.length === 0;

    const focusedId =
      scopeListEl.contains(document.activeElement) && document.activeElement.dataset
        ? document.activeElement.dataset.paperId
        : null;
    scopeListEl.replaceChildren();
    if (!papers.length) {
      scopeListEl.appendChild(el("div", { class: "small muted", text: "本批次暂无论文" }));
      return;
    }
    papers.forEach((paper) => {
      const paperId = paper.paper_id || paper.paperId || paper.id;
      if (!paperId) return;
      const isReadable = paper.status === "readable";
      const checked = isReadable && manualSet.has(paperId);
      const title = paper.title || paper.name || "";
      const metaText = isReadable ? fmtStatus(paper.status) : fmtStatus(paper.status) + "（暂不可提问）";
      const labelParts = [paperId];
      if (title) labelParts.push(title);
      labelParts.push(metaText);
      const item = el(
        "div",
        {
          class: "agent-scope-item row",
          role: "checkbox",
          tabindex: "0",
          "aria-checked": String(checked),
          "aria-disabled": String(!isReadable),
          "aria-label": labelParts.join(" "),
          dataset: { paperId },
          onClick: () => {
            if (!isReadable) return;
            onTogglePaper(paperId, !checked);
          },
          onKeydown: (event) => {
            if (event.key !== " " && event.key !== "Enter") return;
            event.preventDefault();
            if (!isReadable) return;
            onTogglePaper(paperId, !checked);
          },
        },
        [
          el("span", { class: "agent-scope-mark", "aria-hidden": "true", text: checked ? "☑" : "☐" }),
          el("span", { class: "mono", text: paperId }),
          el("span", { class: "small muted", text: metaText }),
        ]
      );
      scopeListEl.appendChild(item);
    });
    if (focusedId) {
      const next = Array.from(scopeListEl.querySelectorAll(".agent-scope-item")).find(
        (node) => node.dataset.paperId === focusedId
      );
      if (next) next.focus();
    }
  };

  const onTogglePaper = (paperId, checked) => {
    if (!context.batchId) return;
    const current = getAgentScope(context.batchId);
    const base = Array.isArray(current) ? current.slice() : [];
    let next;
    if (checked) {
      next = base.includes(paperId) ? base : base.concat(paperId);
    } else {
      next = base.filter((id) => id !== paperId);
    }
    setAgentScope(context.batchId, next);
    renderScopePanel();
    renderContextHead();
    renderSuggestions();
  };

  const onSelectAllReadable = () => {
    if (!context.batchId) return;
    setAgentScope(context.batchId, readableIdsOf(context.papers));
    renderScopePanel();
    renderContextHead();
    renderSuggestions();
  };

  const onClearScope = () => {
    if (!context.batchId) return;
    setAgentScope(context.batchId, []);
    renderScopePanel();
    renderContextHead();
    renderSuggestions();
  };

  const toggleScopePanel = (open) => {
    if (!scopePanel || !scopeToggleBtn) return;
    const next = typeof open === "boolean" ? open : scopePanel.hidden;
    scopePanel.hidden = !next;
    scopeToggleBtn.setAttribute("aria-expanded", String(next));
    if (next) renderScopePanel();
  };

  const saveDraft = (value) => {
    const text = value || "";
    context._draft = text;
    if (!context.batchId) return;
    const state = getBatchState(context.batchId);
    const drafts = Object.assign({}, state.drafts, { agent: text.slice(0, 500) });
    updateBatchState(context.batchId, { drafts });
  };

  const isSending = () => !!(sendBtn && sendBtn.disabled);

  const buildSuggestInput = () => ({
    papers: Array.isArray(context.papers) ? context.papers : [],
    tab: context.tab || "papers",
    recentMessages: context.batchId ? getAgentMessages(context.batchId).slice(-5) : [],
    scope: computeScopeDecision(),
    cursor: suggestCursor,
    exclude: suggestExclude,
  });

  const setSuggestDisabled = (disabled) => {
    if (!suggestSlot) return;
    suggestSlot.querySelectorAll("button").forEach((button) => {
      button.setAttribute("aria-disabled", String(disabled));
      button.classList.toggle("is-disabled", disabled);
    });
  };

  const focusSuggestAt = (index) => {
    if (!suggestList) return;
    const chips = Array.from(suggestList.querySelectorAll(".suggest-chip"));
    if (!chips.length) return;
    const target = Math.min(Math.max(index, 0), chips.length - 1);
    chips.forEach((chip, i) => {
      chip.tabIndex = i === target ? 0 : -1;
      chip.setAttribute("aria-selected", String(i === target));
    });
    chips[target].focus();
  };

  const renderSuggestions = () => {
    if (!mounted || !suggestSlot) return;
    if (inputEl && (inputEl.value || "").trim()) {
      suggestSlot.hidden = true;
      suggestSlot.setAttribute("aria-hidden", "true");
      return;
    }
    const previousIds = lastSuggestIds;
    const items = deriveSuggestions(buildSuggestInput());
    suggestSlot.replaceChildren();
    suggestList = null;
    if (!items.length) {
      suggestSlot.hidden = true;
      suggestSlot.setAttribute("aria-hidden", "true");
      lastSuggestIds = [];
      return;
    }
    suggestSlot.hidden = false;
    suggestSlot.removeAttribute("aria-hidden");
    lastSuggestIds = items.map((item) => item.id);
    const disabled = isSending();
    suggestList = el("div", {
      class: "agent-suggests",
      role: "listbox",
      "aria-label": "推荐操作",
    });
    items.forEach((item, index) => {
      const chip = el("button", {
        class: "suggest-chip",
        type: "button",
        role: "option",
        "aria-selected": String(index === 0),
        tabindex: index === 0 ? "0" : "-1",
        "aria-disabled": String(disabled),
        text: item.label,
        onClick: () => handleSuggestion(item),
      });
      chip.dataset.suggestionId = item.id;
      suggestList.appendChild(chip);
    });
    suggestSlot.appendChild(suggestList);
    const overlap = items.some((item) => previousIds.includes(item.id));
    const refresh = el("button", {
      class: "btn btn-sm suggest-refresh",
      type: "button",
      "aria-label": "换一批推荐",
      "aria-disabled": String(disabled),
      text: "换一批",
      onClick: () => onRefreshSuggestions(),
    });
    if (overlap) {
      refresh.title = "候选已轮换一遍";
      refresh.setAttribute("aria-description", "候选已轮换一遍");
    }
    suggestSlot.appendChild(refresh);
    suggestSlot.setAttribute("aria-label", "意图推荐，已更新 " + items.length + " 条");
  };

  const handleSuggestion = (suggestion) => {
    if (!suggestion || isSending()) return;
    const readable = new Set(readableIdsOf(context.papers));
    const ids = Array.isArray(suggestion.paperIds) ? suggestion.paperIds : null;
    const resolvable =
      suggestion.kind === "generic" ||
      (ids && ids.length > 0 && ids.every((id) => readable.has(id)));
    if (resolvable) {
      panel.send(suggestion.text, { autoSubmit: true });
    } else {
      panel.setDraft(suggestion.text);
      if (inputEl) inputEl.focus();
    }
  };

  const onRefreshSuggestions = () => {
    if (!suggestSlot || isSending()) return;
    suggestExclude = lastSuggestIds.slice();
    suggestCursor += 3;
    renderSuggestions();
    focusSuggestAt(0);
  };

  const renderHistory = () => {
    if (!mounted || !logSlot) return;
    const messages = context.batchId ? getAgentMessages(context.batchId) : [];
    logSlot.replaceChildren();
    messages.forEach((message) => {
      logSlot.appendChild(renderMessageCard(message));
    });
    logSlot.scrollTop = logSlot.scrollHeight;
  };

  const renderMessageCard = (message) => {
    const isUser = message.role === "user";
    const bodyText = el("div", { class: "agent-msg-body small" });
    fillRichText(bodyText, message.text || "");
    return el("div", { class: "agent-msg " + (isUser ? "agent-msg-user" : "agent-msg-assistant") }, [
      el("div", { class: "agent-msg-role", text: isUser ? "我" : "助手" }),
      ...(message.quotes || []).map((quote) => el("blockquote", { class: "agent-message-quote" }, [
        el("div", { class: "small muted", text: quote.paper_id + " · 第 " + quote.page + " 页" }),
        el("div", { class: "small wrap-any", text: quote.quote }),
      ])),
      bodyText,
    ]);
  };

  const appendLive = (message) => {
    if (logSlot) {
      logSlot.appendChild(renderMessageCard(message));
      logSlot.scrollTop = logSlot.scrollHeight;
    }
  };

  const QUOTE_REJECT_TEXT = {
    empty: "引用内容为空，未加入",
    quote_too_long: "单条引用不得超过 200 字，未加入",
    too_many: "最多引用 3 条，请先移除已有引用",
    total_too_long: "引用累计不得超过 800 字，请先移除已有引用",
  };

  const renderQuotes = () => {
    if (!quoteSlot) return;
    quoteSlot.replaceChildren();
    const active = R16_SELECTION_QUOTE_ENABLED && pendingQuotes.length > 0;
    quoteSlot.hidden = !active;
    if (!active) return;
    quoteSlot.appendChild(
      el("div", { class: "agent-quotes-head small muted" }, [
        el("span", { text: "已引用 " + pendingQuotes.length + " 条原文" }),
        el("button", {
          class: "btn btn-sm",
          type: "button",
          "aria-label": "清空引用",
          text: "清空",
          onClick: () => panel.clearQuotes(),
        }),
      ])
    );
    pendingQuotes.forEach((quote, index) => {
      quoteSlot.appendChild(
        el("div", { class: "agent-quote" }, [
          el("div", { class: "agent-quote-text small wrap-any", text: quote.quote }),
          el("div", {
            class: "agent-quote-meta small muted",
            text: quote.label || quote.paper_id + " · 第 " + quote.page + " 页",
          }),
          el("button", {
            class: "btn btn-sm",
            type: "button",
            "aria-label": "移除引用",
            text: "移除",
            onClick: () => panel.removeQuote(index),
          }),
        ])
      );
    });
    if (quotesOffline) {
      quoteSlot.appendChild(el("div", { class: "small muted", text: "离线：未发送至模型" }));
    }
  };

  const addQuote = (quote) => {
    if (!R16_SELECTION_QUOTE_ENABLED) return false;
    const outcome = mergeQuotes(pendingQuotes, quote);
    if (!outcome.ok) {
      if (hintEl) hintEl.textContent = QUOTE_REJECT_TEXT[outcome.reason] || "引用未被接受";
      return false;
    }
    pendingQuotes = outcome.quotes;
    quotesOffline = false;
    renderQuotes();
    if (inputEl) inputEl.focus();
    if (hintEl) hintEl.textContent = "已加入引用，输入问题后发送";
    return true;
  };

  const removeQuote = (target) => {
    const index = typeof target === "number" ? target : pendingQuotes.indexOf(target);
    if (index < 0 || index >= pendingQuotes.length) return false;
    pendingQuotes = pendingQuotes.filter((_item, i) => i !== index);
    renderQuotes();
    return true;
  };

  const clearQuotes = () => {
    pendingQuotes = [];
    quotesOffline = false;
    renderQuotes();
  };

  const panel = {
    mount(containerEl, options = {}) {
      if (options && Array.isArray(options.papers)) {
        context.papers = options.papers;
      }
      containerEl.classList.add("agent-panel");
      // 上下文头部（AP-04）
      const contextHead = el("div", { class: "agent-context stack", "aria-live": "polite" });
      const head = el("div", { class: "agent-head" }, [
        el("h2", { class: "agent-title", text: "阅读助手" }),
        el("span", { class: "small muted", text: "直接说你想了解什么，我来阅读和整理" }),
      ]);
      inputEl = el("textarea", {
        class: "input agent-input",
        placeholder: "例如：帮我速读这篇 / 比较这两篇的方法 / P2 的作者是谁",
        "aria-label": "向阅读助手输入请求",
      });
      inputEl.maxLength = MAX_TEXT;
      sendBtn = el("button", { class: "btn btn-primary", type: "button", text: "发送" });
      hintEl = el("div", { class: "small muted", text: "", "aria-live": "polite" });
      logSlot = el("div", { class: "agent-log", "aria-label": "助手对话记录" });
      quoteSlot = el("div", {
        class: "agent-quotes stack",
        "aria-label": "已引用原文",
        hidden: true,
      });
      const inputRow = el("div", { class: "row agent-input-row" }, [inputEl, sendBtn]);

      scopeToggleBtn = el("button", {
        class: "btn btn-sm agent-scope-toggle",
        type: "button",
        "aria-expanded": "false",
        "aria-controls": "agent-scope-panel",
        "aria-haspopup": "true",
        text: "论文范围 · 未启用",
        onClick: () => toggleScopePanel(),
      });
      scopeSelectAllBtn = el("button", {
        class: "btn btn-sm",
        type: "button",
        text: "全选可读",
        onClick: () => onSelectAllReadable(),
      });
      scopeClearBtn = el("button", {
        class: "btn btn-sm",
        type: "button",
        text: "清空",
        onClick: () => onClearScope(),
      });
      scopeCountEl = el("span", {
        class: "small muted agent-scope-count",
        "aria-live": "polite",
        text: "已选 0 篇",
      });
      scopeListEl = el("div", {
        class: "agent-scope-list stack",
        role: "group",
        "aria-label": "选择论文范围",
      });
      scopePanel = el("div", { class: "agent-scope-panel stack", id: "agent-scope-panel", hidden: true }, [
        el("div", { class: "row agent-scope-toolbar" }, [scopeSelectAllBtn, scopeClearBtn, scopeCountEl]),
        scopeListEl,
      ]);
      const scopeSlot = el("div", { class: "agent-scope" }, [scopeToggleBtn, scopePanel]);
      scopeListEl.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          toggleScopePanel(false);
          scopeToggleBtn.focus();
          return;
        }
        if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
        const items = Array.from(scopeListEl.querySelectorAll(".agent-scope-item"));
        const index = items.indexOf(document.activeElement);
        if (index < 0) return;
        event.preventDefault();
        const nextIndex =
          event.key === "ArrowDown" ? Math.min(items.length - 1, index + 1) : Math.max(0, index - 1);
        if (items[nextIndex]) items[nextIndex].focus();
      });
      suggestSlot = el("div", { class: "agent-suggest", "aria-live": "polite", "aria-label": "意图推荐" });
      suggestSlot.addEventListener("keydown", (event) => {
        if (!suggestList) return;
        const chips = Array.from(suggestList.querySelectorAll(".suggest-chip"));
        const index = chips.indexOf(document.activeElement);
        if (index < 0) return;
        let next = index;
        if (event.key === "ArrowRight") next = Math.min(chips.length - 1, index + 1);
        else if (event.key === "ArrowLeft") next = Math.max(0, index - 1);
        else if (event.key === "Home") next = 0;
        else if (event.key === "End") next = chips.length - 1;
        else return;
        event.preventDefault();
        focusSuggestAt(next);
      });

      containerEl.replaceChildren(
        head,
        contextHead,
        scopeSlot,
        logSlot,
        quoteSlot,
        inputRow,
        suggestSlot,
        hintEl
      );
      mounted = true;

      sendBtn.addEventListener("click", () => panel.send());
      inputEl.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey) {
          event.preventDefault();
          panel.send();
        }
      });
      inputEl.addEventListener("input", () => {
        const value = inputEl.value || "";
        saveDraft(value);
        if (value.trim()) {
          if (suggestSlot) {
            suggestSlot.hidden = true;
            suggestSlot.setAttribute("aria-hidden", "true");
          }
          return;
        }
        renderSuggestions();
      });

      renderContextHead();
      renderHistory();
      renderQuotes();
      renderScopePanel();
      renderSuggestions();
      const input = containerEl.querySelector("textarea");
      if (input) input.value = panel.getDraft();
    },

    setContext(next) {
      const previousBatch = context.batchId;
      context = Object.assign({}, context, next);
      if (mounted) {
        maybePruneScope();
        renderContextHead();
        renderScopePanel();
        renderSuggestions();
        if (next.batchId && next.batchId !== previousBatch) {
          // 批次切换：整体更换聊天记录（AP-08）；引用不跨批次携带
          context._draft = "";
          pendingQuotes = [];
          quotesOffline = false;
          renderHistory();
          renderQuotes();
          if (inputEl) inputEl.value = panel.getDraft();
        }
      }
    },

    getDraft() {
      if (context.batchId) {
        const state = getBatchState(context.batchId);
        const saved = state.drafts && typeof state.drafts.agent === "string" ? state.drafts.agent : "";
        if (saved) return saved;
      }
      return context._draft || "";
    },

    setDraft(value) {
      const text = value || "";
      context._draft = text;
      if (inputEl && value !== null && value !== undefined) {
        inputEl.value = text;
      }
      if (value !== null && value !== undefined) {
        saveDraft(text);
      }
    },

    appendMessage(message) {
      appendLive(message);
    },

    addQuote(quote) {
      return addQuote(quote);
    },

    removeQuote(target) {
      return removeQuote(target);
    },

    clearQuotes() {
      clearQuotes();
    },

    getQuotes() {
      return pendingQuotes.slice();
    },

    notifyTaskTerminal(batchId, entry) {
      // AT-06：仅当提交时批次＝当前批次才在面板提示详情；否则轻提示
      if (!mounted) return;
      const current = context.batchId;
      if (batchId === current) {
        if (entry.status === "completed") {
          appendLive({ role: "assistant", text: "任务已完成：" + (entry.action || "") + "（" + entry.taskId + "）", ts: Date.now() });
        } else {
          appendLive({
            role: "assistant",
            text: "任务结束：" + (entry.status || "failed") + (entry.failureNote ? "，" + entry.failureNote : ""),
            ts: Date.now(),
          });
        }
      }
    },

    async send(textOverride, options) {
      if (sending) return;
      const batchId = context.batchId; // 闭包固定（AT-01）
      if (!batchId || !inputEl) {
        hintEl && (hintEl.textContent = "尚未进入批次工作空间。");
        return;
      }
      const source = typeof textOverride === "string" ? textOverride : inputEl.value;
      const text = (source || "").trim();
      if (!text) {
        hintEl.textContent = "请输入请求内容。";
        return;
      }
      if (options && options.autoSubmit === false) {
        panel.setDraft(text);
        inputEl.focus();
        return;
      }
      const decision = computeScopeDecision();
      const scope = decision.ids;
      sending = true;
      sendBtn.disabled = true;
      setSuggestDisabled(true);
      hintEl.textContent = "正在阅读你的请求…";
      const sentQuotes = pendingQuotes.map((quote) => ({ ...quote }));
      let accepted = false;
      try {
        const history = getAgentMessages(batchId).slice(-8).map(({ role, text }) => ({ role, text }));
        const userMessage = { role: "user", text, quotes: sentQuotes, ts: Date.now() };
        appendAgentMessage(batchId, userMessage);
        appendLive(userMessage);
        const payload = buildPayload(batchId, text, decision, sentQuotes);
        payload.conversational = true;
        payload.history = history;
        panel.setDraft("");
        clearQuotes();
        const response = await post("/api/v1/agent", payload, { timeout: 600000 });
        accepted = true;
        if (!mounted || context.batchId !== batchId) return;
        const responses = response.route === "conversation" ? response.responses || [] : [response];
        if (response.route === "conversation" && !responses.length) {
          appendAgentMessage(batchId, { role: "assistant", text: response.message, ts: Date.now() });
          appendLive({ role: "assistant", text: response.message, ts: Date.now() });
        }
        for (const data of responses) {
        hintEl.textContent = "";
        quotesOffline = Boolean(
          data.route === "rag_qa" && data.mode === "retrieval" && pendingQuotes.length
        );
        if (pendingQuotes.length) renderQuotes();
        appendAgentMessage(batchId, {
          role: "assistant",
          text: summarizeResponse(data),
          route: data.route,
          traceId: data.trace_id,
          status: data.status,
          resultTab: data.route === "speed_read" ? "card" : data.route === "comparison" ? "compare" : null,
          ts: Date.now(),
        });
        appendLive({ role: "assistant", text: summarizeResponse(data), traceId: data.trace_id, ts: Date.now() });
        // 渲染响应摘要（技能成功仅一行摘要 + 入口，不再内联完整结果）
        renderAgentResponse(data, batchId, logSlot, {
          onOpenResult: (ref, result) => {
            if (onOpenResult) onOpenResult(ref, result);
          },
        });
        await deliverAgentResult(data, onOpenResult);
        if (data.task_id && data.status === "running") {
          const action = data.route === "speed_read" ? "card" : "compare";
          const taskPapers = (data.intent && data.intent.paper_ids) || scope || [];
          if (!hasActiveTask(batchId, action, taskPapers)) {
            registerTask({ batchId, taskId: data.task_id, action, paperIds: taskPapers });
          }
          hintEl.textContent = "正在生成，完成后会自动显示…";
          try {
            const handle = pollTask(data.task_id);
            const task = await (handle && handle.promise ? handle.promise : handle);
            const trace = await get("/api/v1/traces/" + encodeURIComponent(data.trace_id)).catch(() => null);
            if ((trace && trace.status === "success") || (task.status === "completed" && (!trace || trace.status === "running"))) {
              const ref = resultRefFromTask(action, task, {
                paperId: (data.intent && data.intent.paper_ids || [])[0],
              });
              const completedMessage = {
                role: "assistant",
                text: "任务完成，结果已进入对应选项卡。",
                traceId: data.trace_id,
                status: "success",
                resultTab: action,
                ts: Date.now(),
              };
              appendAgentMessage(batchId, completedMessage);
              if (mounted && context.batchId === batchId) appendLive(completedMessage);
              hintEl.textContent = "";
              updateTaskEntry(batchId, data.task_id, { status: "completed", resultRef: ref });
              if (ref && onOpenResult && mounted && context.batchId === batchId) await onOpenResult(ref);
            } else if (trace && trace.status === "failed") {
              const note = failureText(trace.termination_reason);
              hintEl.textContent = note;
              updateTaskEntry(batchId, data.task_id, {
                status: "failed",
                failureNote: note,
              });
            } else {
              hintEl.textContent = "结果状态校验失败，可重试。";
            }
          } catch (error) {
            toastError(error);
            updateTaskEntry(batchId, data.task_id, {
              status: "failed",
              failureNote: describeError(error),
            });
          }
        }
        }
      } catch (error) {
        // AP 异常 2：可读文案进聊天流，草稿保留
        if (!accepted && mounted && context.batchId === batchId) {
          panel.setDraft(text);
          for (const quote of sentQuotes) addQuote(quote);
        }
        hintEl.textContent = "";
        appendLive({ role: "assistant", text: "请求失败：" + describeError(error), ts: Date.now() });
      } finally {
        sending = false;
        sendBtn.disabled = false;
        setSuggestDisabled(false);
      }
    },

    destroy() {
      mounted = false;
    },
  };

  return panel;
}

export function buildPayload(batchId, text, resolution, quotes) {
  const payload = { batch_id: batchId, text, trigger_source: "natural_language" };
  if (resolution && resolution.mode !== "empty" && Array.isArray(resolution.ids) && resolution.ids.length) {
    payload.paper_ids = resolution.ids.slice();
  }
  if (R16_SELECTION_QUOTE_ENABLED && Array.isArray(quotes) && quotes.length) {
    payload.quotes = quotes.map((quote) => ({
      paper_id: quote.paper_id,
      page: quote.page,
      para: quote.para === undefined ? null : quote.para,
      quote: quote.quote,
    }));
  }
  return payload;
}

function summarizeResponse(data) {
  const label = ROUTE_LABELS[data.route] || data.route;
  const scope = (data.intent && data.intent.paper_ids || []).join("、");
  if (data.status === "failed") return data.message || (data.error && data.error.message) || "这次处理没有完成，可以重试。";
  if (data.status === "rejected") {
    return "已拒答：" + ((data.rejection || {}).message || "越界请求");
  }
  if (data.status === "clarification_needed") {
    return (data.clarification || {}).message || "你想了解哪篇论文？";
  }
  if (data.status === "running") {
    return "正在为" + scope + "生成结果，完成后会自动显示。";
  }
  if (data.route === "rag_qa" && data.result && data.result.groups) {
    return "已阅读" + scope + "，回答与原文依据已更新到问答栏。";
  }
  if (data.route === "metadata_query" && data.result) {
    return "已查到" + scope + "的论文信息。";
  }
  return "已为" + scope + "生成" + (data.route === "speed_read" ? "速读卡" : data.route === "comparison" ? "对比表" : label) + "。";
}
