// r11 Agent 常驻面板（spec AP-01~08 / design 2.5）：
// 工作空间右侧常驻组件（渲染逻辑迁移自 views/agent.js，行为零改动）。
// 复用 r9 统一编排入口 POST /api/v1/agent（AP-01，无新增端点）；
// 聊天记录经 batch_state 按 batchId 存取（AP-08）；
// 上下文（setContext 固定批次与论文范围）仅用于意图消解（AP-04/05/06）。
import { el } from "../dom.js";
import { get, post, pollTask, describeError } from "../api.js";
import { citationList, citationDetails } from "./citation.js";
import { toastError } from "./toast.js";
import {
  getAgentMessages,
  appendAgentMessage,
} from "../batch_state.js";
import { registerTask, hasActiveTask, updateTaskEntry } from "../task_registry.js";

const MAX_TEXT = 500;

const ROUTE_LABELS = {
  rag_qa: "论文问答",
  speed_read: "文献速读",
  comparison: "文献比较",
  metadata_query: "元数据查询",
  rejected: "越界拒答",
  clarification: "需要澄清",
};

function modeLabel(mode) {
  if (mode === "online_assisted") {
    return "在线辅助（模型归纳，附出处）";
  }
  return "离线规则执行（原文摘录，非模型归纳）";
}

function renderGroups(result, batchId) {
  const nodes = [];
  for (const group of result.groups || []) {
    const points = (group.points || []).map((point) =>
      el("li", { class: "stack" }, [
        el("div", { text: point.text || "" }),
        citationList(point.citations, batchId),
        citationDetails(point.citations, batchId),
      ])
    );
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
      el("td", { text: item.status || "" }),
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

function renderSkillResult(result, batchId) {
  if ((result.header || {}).paper_id) {
    const sections = (result.sections || []).map((section) =>
      el("div", { class: "card" }, [
        el("h3", { text: section.label || section.section || "" }),
        el(
          "ul",
          { class: "stack" },
          (section.points || []).map((point) =>
            el("li", { class: "stack" }, [
              el("div", { text: point.text || "" }),
              point.state === "missing" ? null : citationList(point.citations || [], batchId),
            ])
          )
        ),
      ])
    );
    return sections;
  }
  const columns = result.columns || [];
  const dimensions = result.dimensions || [];
  const bodyRows = dimensions.map((dimension) =>
    el(
      "tr",
      {},
      [el("td", { text: (result.rows || []).find((row) => row.dimension === dimension)?.label || dimension })].concat(
        columns.map((column) => {
          const cell = ((result.cells || {})[dimension] || {})[column.paper_id] || {};
          return el("td", { text: cell.text || "未在当前可读证据中检索到充分依据" });
        })
      )
    )
  );
  return [
    el("div", { class: "card" }, [
      el("h3", { text: "对比矩阵（" + columns.length + " 篇）" }),
      el("table", { class: "table" }, [
        el("thead", {}, [
          el("tr", {}, [el("th", { text: "维度" })].concat(
            columns.map((column) => el("th", { text: column.title_short || column.paper_id }))
          )),
        ]),
        el("tbody", {}, bodyRows),
      ]),
    ]),
  ];
}

// 面板内响应渲染（迁移自 renderAgentResponse：追加「查看结果」入口 AP-07）
function renderAgentResponse(data, batchId, resultSlot, callbacks) {
  const routeLabel = ROUTE_LABELS[data.route] || data.route;
  const nodes = [
    el("div", { class: "card" }, [
      el("h3", { text: routeLabel + "（" + (data.intent?.category || "") + "）" }),
      el("div", { class: "small muted" }, [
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
  if (result) {
    if (data.route === "rag_qa") {
      nodes.push(...renderGroups(result, batchId));
      if (result.notice) {
        nodes.push(el("p", { class: "small muted", text: result.notice }));
      }
    } else if (data.route === "metadata_query") {
      nodes.push(renderMetadata(result));
    } else if (data.route === "speed_read" || data.route === "comparison") {
      nodes.push(...renderSkillResult(result, batchId));
    }
  }
  if (data.task_id && data.status === "running") {
    nodes.push(
      el("p", { class: "small muted", text: "生成任务进行中（" + data.task_id + "），完成后自动更新。" })
    );
  }
  // AP-07：结构化结果进入主区域的「查看结果」入口
  if (callbacks && callbacks.onViewResult && data.status === "success") {
    if (data.route === "speed_read" && (result?.header || {}).paper_id) {
      nodes.push(
        el("button", {
          class: "btn btn-sm btn-primary",
          type: "button",
          text: "查看速读卡",
          onClick: () => callbacks.onViewResult("card", { card: (result.header || {}).paper_id }),
        })
      );
    } else if (data.route === "comparison" && result?.table_id) {
      nodes.push(
        el("button", {
          class: "btn btn-sm btn-primary",
          type: "button",
          text: "查看对比表",
          onClick: () => callbacks.onViewResult("compare", { table: result.table_id }),
        })
      );
    }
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
  // 闭包固定的批次上下文（setContext 注入，AP-04/05）
  let context = { batchId: null, topic: null, tab: null, viewing: null, selections: null };
  let mounted = false;
  let logSlot = null;
  let inputEl = null;
  let hintEl = null;
  let sendBtn = null;

  const paperScope = () => {
    // AP-05：viewing 单篇→[该篇]；勾选集合（compare 优先，其次 qa 提问域）
    // →集合；不可确定→null（省略 paper_ids，由后端口径请求澄清）
    if (context.viewing && context.viewing.card) {
      return [context.viewing.card];
    }
    if (context.selections && typeof context.selections === "object") {
      const compare = context.selections.compare;
      if (Array.isArray(compare) && compare.length) {
        return compare.slice();
      }
      const qa = context.selections.qa;
      if (Array.isArray(qa) && qa.length) {
        return qa.slice();
      }
    }
    if (Array.isArray(context.selections) && context.selections.length) {
      return context.selections.slice();
    }
    return null;
  };

  const renderContextHead = () => {
    const head = mounted ? null : null;
    if (!mounted) return;
    const headSlot = logSlot.parentElement.querySelector(".agent-context");
    if (headSlot) {
      const scope = paperScope();
      headSlot.replaceChildren(
        el("div", { class: "small muted" }, [
          el("span", { text: "当前批次：" + (context.topic || context.batchId || "—") }),
        ]),
        el("div", { class: "small muted" }, [
          el("span", {
            text: "论文范围：" + (scope ? scope.join("、") : "未选定（对象不明确时会请求澄清）"),
          }),
        ])
      );
    }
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
    return el("div", { class: "agent-msg " + (isUser ? "agent-msg-user" : "agent-msg-assistant") }, [
      el("div", { class: "agent-msg-role", text: isUser ? "我" : "助手" }),
      el("div", { class: "agent-msg-body small", text: message.text || "" }),
      message.traceId
        ? el("div", { class: "small muted mono", text: message.traceId })
        : null,
    ]);
  };

  const appendLive = (message) => {
    if (logSlot) {
      logSlot.appendChild(renderMessageCard(message));
      logSlot.scrollTop = logSlot.scrollHeight;
    }
  };

  const panel = {
    mount(containerEl) {
      containerEl.classList.add("agent-panel");
      // 上下文头部（AP-04）
      const contextHead = el("div", { class: "agent-context stack", "aria-live": "polite" });
      const head = el("div", { class: "agent-head" }, [
        el("h2", { class: "agent-title", text: "阅读助手" }),
        el("span", { class: "small muted", text: "意图由规则判定 · 越界明确拒答" }),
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
      const inputRow = el("div", { class: "row agent-input-row" }, [inputEl, sendBtn]);
      containerEl.replaceChildren(head, contextHead, logSlot, inputRow, hintEl);
      mounted = true;

      sendBtn.addEventListener("click", () => panel.send());
      inputEl.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey) {
          event.preventDefault();
          panel.send();
        }
      });

      renderContextHead();
      renderHistory();
      const input = containerEl.querySelector("textarea");
      if (input) input.value = panel.getDraft();
    },

    setContext(next) {
      const previousBatch = context.batchId;
      context = Object.assign({}, context, next);
      if (mounted) {
        renderContextHead();
        if (next.batchId && next.batchId !== previousBatch) {
          // 批次切换：整体更换聊天记录（AP-08）
          if (previousBatch) panel.setDraft(null);
          renderHistory();
        }
      }
    },

    getDraft() {
      return context._draft || "";
    },

    setDraft(value) {
      context._draft = value || "";
      if (inputEl && value !== null && value !== undefined) {
        inputEl.value = value;
      }
    },

    appendMessage(message) {
      appendLive(message);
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

    async send() {
      const batchId = context.batchId; // 闭包固定（AT-01）
      if (!batchId || !inputEl) {
        hintEl && (hintEl.textContent = "尚未进入批次工作空间。");
        return;
      }
      const text = (inputEl.value || "").trim();
      if (!text) {
        hintEl.textContent = "请输入请求内容。";
        return;
      }
      const scope = paperScope();
      sendBtn.disabled = true;
      hintEl.textContent = "正在编排…";
      try {
        appendAgentMessage(batchId, { role: "user", text });
        appendLive({ role: "user", text, ts: Date.now() });
        inputEl.value = "";
        const payload = {
          batch_id: batchId,
          text,
          trigger_source: "natural_language",
        };
        if (scope && scope.length) {
          payload.paper_ids = scope; // AP-05 结构化信号
        }
        const data = await post("/api/v1/agent", payload);
        hintEl.textContent = "";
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
        // 渲染详细结果卡（拒答/澄清/命中内容）
        renderAgentResponse(data, batchId, logSlot, {
          onViewResult: (tab, viewing) => {
            if (onOpenResult) onOpenResult(tab, viewing);
          },
        });
        if (data.task_id && data.status === "running") {
          const action = data.route === "speed_read" ? "card" : "compare";
          if (!hasActiveTask(batchId, action, scope || [])) {
            registerTask({ batchId, taskId: data.task_id, action, paperIds: scope || [] });
          }
          try {
            await pollTask(data.task_id);
            const refreshed = await get("/api/v1/traces/" + encodeURIComponent(data.trace_id));
            if (refreshed && refreshed.status === "success" && refreshed.result) {
              appendAgentMessage(batchId, {
                role: "assistant",
                text: "任务完成，结果已进入对应选项卡。",
                traceId: data.trace_id,
                status: "success",
                resultTab: data.route === "speed_read" ? "card" : data.route === "comparison" ? "compare" : null,
                ts: Date.now(),
              });
              renderAgentResponse({ ...data, status: "success", result: refreshed.result }, batchId, logSlot, {
                onViewResult: (tab, viewing) => {
                  if (onOpenResult) onOpenResult(tab, viewing);
                },
              });
            } else {
              hintEl.textContent = "任务已完成，可在速读卡/文献比较选项卡查看结果。";
            }
          } catch (error) {
            toastError(error);
            updateTaskEntry(batchId, data.task_id, {
              status: "failed",
              failureNote: describeError(error),
            });
          }
        }
      } catch (error) {
        // AP 异常 2：可读文案进聊天流，草稿保留
        inputEl.value = text;
        hintEl.textContent = "";
        appendLive({ role: "assistant", text: "请求失败：" + describeError(error), ts: Date.now() });
      } finally {
        sendBtn.disabled = false;
      }
    },

    destroy() {
      mounted = false;
    },
  };

  return panel;
}

function summarizeResponse(data) {
  const label = ROUTE_LABELS[data.route] || data.route;
  if (data.status === "rejected") {
    return "已拒答：" + ((data.rejection || {}).message || "越界请求");
  }
  if (data.status === "clarification_needed") {
    return "需要澄清：" + ((data.clarification || {}).message || "");
  }
  if (data.status === "running") {
    return label + "任务已提交（" + (data.task_id || "") + "），完成后自动更新。";
  }
  if (data.route === "rag_qa" && data.result && data.result.groups) {
    return label + "已返回 " + data.result.groups.length + " 组带引用回答。";
  }
  if (data.route === "metadata_query" && data.result) {
    return label + "命中 " + (data.result.total || 0) + " 条元数据。";
  }
  return label + "完成。";
}