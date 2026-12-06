import { el } from "../dom.js";
import { get, post, pollTask, describeError } from "../api.js";
import { bus } from "../context.js";
import { citationList, citationDetails } from "../components/citation.js";
import { emptyState } from "../components/empty.js";
import { toastError } from "../components/toast.js";
import { fmtTime } from "../fmt.js";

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
    const points = (group.points || []).map((point, index) =>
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

function renderSkillResult(result) {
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
              point.state === "missing" ? null : citationList(point.citations || [], bus.getBatchId()),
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

function renderAgentResponse(data, batchId, resultSlot) {
  const routeLabel = ROUTE_LABELS[data.route] || data.route;
  const head = el("div", { class: "card" }, [
    el("h3", { text: "路由结果：" + routeLabel }),
    el("div", { class: "small muted" }, [
      el("span", { text: "意图：" + (data.intent?.category || "") + "（规则判定） · " }),
      el("span", { text: "模式：" + modeLabel(data.mode) + " · " }),
      el("span", { text: "状态：" + (data.status || "") + " · " }),
      el("span", { text: "trace：" + (data.trace_id || "") }),
    ]),
  ]);
  const nodes = [head];
  if (data.status === "rejected" && data.rejection) {
    nodes.push(
      el("div", { class: "card notice" }, [el("p", { text: data.rejection.message })])
    );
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
      nodes.push(...renderSkillResult(result));
    }
  }
  if (data.task_id && data.status === "running") {
    nodes.push(
      el("p", { class: "small muted", text: "生成任务进行中（" + data.task_id + "），完成后自动更新。" })
    );
  }
  resultSlot.replaceChildren(...nodes);
}

export async function mount(container) {
  const batchId = bus.getBatchId();
  const page = el("section", { class: "stack" });
  container.replaceChildren(page);
  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "阅读助手 Agent" }),
        el("p", {
          class: "page-sub",
          text: "自然语言入口：意图由规则判定并路由到问答、速读、比较或元数据查询；越界请求明确拒答。",
        }),
      ]),
    ])
  );

  if (!batchId) {
    page.appendChild(
      emptyState({
        title: "尚未选择批次",
        text: "请先创建或打开一个批次。",
        actionLabel: "前往批次",
        onAction: () => bus.navigate("batches"),
      })
    );
    return null;
  }

  const input = el("textarea", {
    class: "input",
    placeholder: "例如：帮我速读 P1 / 比较 P1 和 P2 的方法 / P2 的作者是谁 / P1 用了什么数据集",
  });
  input.maxLength = MAX_TEXT;
  const sendBtn = el("button", { class: "btn btn-primary", type: "button", text: "发送" });
  const resultSlot = el("div", { class: "stack" });
  const hint = el("p", { class: "small muted", text: "" });

  const send = async () => {
    const text = (input.value || "").trim();
    if (!text) {
      hint.textContent = "请输入请求内容。";
      return;
    }
    sendBtn.disabled = true;
    hint.textContent = "正在编排…";
    try {
      const data = await post("/api/v1/agent", {
        batch_id: batchId,
        text,
        trigger_source: "natural_language",
      });
      hint.textContent = "";
      renderAgentResponse(data, batchId, resultSlot);
      if (data.task_id && data.status === "running") {
        try {
          await pollTask(data.task_id);
          const refreshed = await get(
            "/api/v1/traces/" + encodeURIComponent(data.trace_id)
          );
          if (refreshed && refreshed.status === "success" && refreshed.result) {
            renderAgentResponse({ ...data, status: "success", result: refreshed.result }, batchId, resultSlot);
          } else {
            hint.textContent = "任务已完成，可在速读卡/对比表页面查看结果。";
          }
        } catch (error) {
          toastError(error);
        }
      }
    } catch (error) {
      hint.textContent = describeError(error);
    } finally {
      sendBtn.disabled = false;
    }
  };

  sendBtn.addEventListener("click", send);
  page.appendChild(
    el("div", { class: "card" }, [el("div", { class: "row" }, [input, sendBtn]), hint])
  );
  page.appendChild(resultSlot);
  return null;
}