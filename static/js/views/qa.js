import { el } from "../dom.js";
import { get, post, describeError, fillTranslations } from "../api.js";
import { bus } from "../context.js";
import { citationDetails, citationList, citedParagraph } from "../components/citation.js";
import { bindDraft, bindChecks } from "../batch_state.js";
import {
  computeSourceHash,
  detectSourceLang,
  summaryNotice,
  translationBlock,
  translationNotice,
  translationOf,
} from "../components/bilingual.js";
import { openDialog } from "../components/confirm.js";
import { emptyState, errorState } from "../components/empty.js";
import { toastError } from "../components/toast.js";
import { fmtCapability, fmtMode, fmtStatus, fmtTime } from "../fmt.js";
import { fillRichText } from "../math_render.js";

const MAX_QUESTION = 500;

function renderPoint(point, slotId, batchId) {
  let node = null;

  const request = async (button) => {
    button.disabled = true;
    try {
      const sourceText = String(point.text || "");
      const hash = await computeSourceHash(sourceText);
      const data = await fillTranslations(batchId, [
        { slot_id: slotId, text_hash: hash, source_text: sourceText },
      ]);
      const hit = (data.results || {})[slotId] || { status: "failed" };
      point.translation = {
        status: hit.status,
        text: hit.status === "ok" ? hit.text : null,
        chars: Number(hit.chars || 0),
        engine: hit.engine || null,
        truncated: Boolean(hit.truncated),
      };
      if (node && node.parentNode) {
        build();
      }
    } catch (error) {
      button.disabled = false;
      toastError(error);
    }
  };

  const build = () => {
    const translation = translationOf(point);
    const next = translationBlock({
      original: point.text || "",
      status: translation.status,
      text: translation.text,
      chars: translation.chars,
      truncated: Boolean(translation.truncated),
      srcLang: detectSourceLang(point.text),
      dstLang: "zh",
      collapsible: true,
      defaultOpen: true,
      onGenerate: (button) => request(button),
      onRetry: (button) => request(button),
    });
    if (node && node.parentNode) {
      node.replaceWith(next);
    }
    node = next;
    return next;
  };

  return build();
}

function renderResult(result, batchId) {
  if (result.mode === "model_reading") {
    return el("article", { class: "panel reading-answer" }, [
      el("div", { class: "panel-head" }, [el("h2", { text: "回答" })]),
      el("div", { class: "panel-body" }, (result.points || []).length
        ? result.points.map((point) => citedParagraph(point.text, point.citations, batchId))
        : [el("p", { text: result.notice || "论文中没有足够依据回答这个问题。" })]),
    ]);
  }
  const scope = result.scope || {};
  const head = el("div", { class: "row" }, [
    el("span", { class: "badge badge-mode", text: fmtMode(result.mode) }),
    result.degraded
      ? el("span", { class: "badge badge-level-warn", text: "已降级" })
      : null,
    el("span", {
      class: "small muted",
      text:
        "检索 " +
        (scope.papers || []).length +
        " 篇论文 / " +
        (scope.pages_searched || 0) +
        " 页",
    }),
  ]);

  if (scope.determination === "out_of_scope") {
    const noticeText = el("div", { class: "empty-text" });
    fillRichText(noticeText, result.notice || "");
    return el("div", { class: "panel" }, [
      el("div", { class: "panel-head" }, [el("h2", { text: "回答" })]),
      el("div", { class: "panel-body stack" }, [
        head,
        el("div", { class: "empty" }, [
          el("div", { class: "empty-title", text: "未在已入库论文中找到依据" }),
          noticeText,
        ]),
      ]),
    ]);
  }

  const groups = (result.groups || []).map((group, groupIndex) => {
    const points = (group.points || []).map((point, itemIndex) =>
      el("div", { class: "card-item" }, [
        el("div", { class: "grow stack" }, [
          el("div", { class: "row" }, [
            el("span", {
              class: "chip",
              text: point.kind === "quote" ? "原文摘录" : "归纳",
            }),
            renderPoint(point, "qa:" + groupIndex + ":" + itemIndex, batchId),
          ]),
          citationList(point.citations, batchId),
          citationDetails(point.citations, batchId),
        ]),
      ])
    );
    return el("div", { class: "card-section" }, [
      el("h3", { text: group.paper_id + " · " + (group.title || "未识别标题") }),
      ...points,
    ]);
  });

  const panel = el("div", { class: "panel" }, [
    el("div", { class: "panel-head" }, [
      el("h2", { class: "grow", text: "回答" }),
      el("span", { class: "small muted", text: result.notice || "" }),
    ]),
    el("div", { class: "panel-body" }, [head]),
    ...groups,
  ]);
  const notice = summaryNotice(result.translation_summary);
  return notice ? el("div", { class: "stack" }, [notice, panel]) : panel;
}

export async function mount(container, ctx) {
  const batchId = ctx.batchId;
  const page = el("section", { class: "stack" });
  const capRow = el("div", { class: "row" });
  const noticeSlot = el("div", { class: "notice-slot" });
  container.replaceChildren(page);
  page.appendChild(noticeSlot);
  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "概念问答" }),
        el("p", {
          class: "page-sub",
          text: "仅基于已入库论文正文回答，逐条给出可回查出处；超出范围会明确拒答。",
        }),
        capRow,
      ]),
    ])
  );

  if (!batchId) {
    page.appendChild(
      emptyState({
        title: "尚未选择批次",
        text: "请先创建或打开一个批次。",
        actionLabel: "返回首页",
        onAction: () => ctx.workspace.goHome(),
      })
    );
    return null;
  }

  let batch;
  try {
    batch = await get("/api/v1/batches/" + encodeURIComponent(batchId));
  } catch (error) {
    page.appendChild(
      errorState(error, {
        onRetry: () => ctx.workspace.switchTab("qa"),
      })
    );
    return null;
  }

  const readable = (batch.papers || []).filter((paper) => paper.status === "readable");
  if (!readable.length) {
    page.appendChild(
      emptyState({
        title: "暂无「可提问」论文",
        text: "请先上传论文并等待解析完成。",
        actionLabel: "去上传论文",
        onAction: () => ctx.workspace.switchTab("papers"),
      })
    );
    return null;
  }

  const refreshCapability = async () => {
    try {
      const cap = await get("/api/v1/capabilities");
      const cross = cap.cross_lingual || {};
      const lexicon = cap.lexicon || {};
      noticeSlot.replaceChildren();
      capRow.replaceChildren(
        el("span", {
          class:
            "badge " +
            (cross.level === "online_enhanced" ? "badge-mode" : "badge-invalidated"),
          text: "由模型阅读论文并回答，可直接使用中文提问",
        }),
        el("span", {
          class: "small muted",
          text: "回答中的引用可预览并定位原文",
        })
      );
    } catch (error) {
      capRow.replaceChildren();
    }
  };
  await refreshCapability();

  const sessionId = "s_" + Date.now().toString(36);
  const textarea = el("textarea", {
    class: "textarea",
    rows: "4",
    maxlength: String(MAX_QUESTION),
    placeholder: "例如：这些论文分别使用了什么数据集？",
    "aria-label": "提问内容",
  });
  const counter = el("span", { class: "small muted", text: "0 / " + MAX_QUESTION });
  const errorLine = el("div", { class: "field-error small" });
  const checks = readable.map((paper) => {
    const box = el("input", { type: "checkbox", value: paper.paper_id });
    return {
      paper,
      box,
      node: el("label", { class: "check-item" }, [
        box,
        el("span", { class: "mono", text: paper.paper_id }),
        el("span", { text: paper.title || "" }),
      ]),
    };
  });
  const submitBtn = el("button", { class: "btn btn-primary", type: "button", text: "提问" });
  const recordsBtn = el("button", { class: "btn", type: "button", text: "问答记录" });
  const resultArea = el("div", { class: "stack" });
  const selectedIds = () => checks.filter((item) => item.box.checked).map((item) => item.paper.paper_id);

  // r11：批次级状态接入（BS-01——草稿与勾选随批次保存/恢复）
  const unbindDraft = bindDraft(batchId, "qa", textarea);
  const unbindChecks = bindChecks(
    batchId,
    "qa",
    checks.map((item) => item.box),
    readable.map((paper) => paper.paper_id)
  );
  const reportSelection = () => {
    if (ctx.workspace && ctx.workspace.reportSelections) {
      ctx.workspace.reportSelections({ qa: selectedIds() });
    }
  };
  checks.forEach((item) => item.box.addEventListener("change", reportSelection));
  reportSelection();

  textarea.addEventListener("input", () => {
    counter.textContent = textarea.value.length + " / " + MAX_QUESTION;
    if (textarea.value.length > MAX_QUESTION) {
      errorLine.textContent = "问题最多 500 字";
    } else {
      errorLine.textContent = "";
    }
  });

  const ask = async () => {
    const question = textarea.value.trim();
    if (!question) {
      errorLine.textContent = "请输入问题";
      textarea.focus();
      return;
    }
    if (question.length > MAX_QUESTION) {
      errorLine.textContent = "问题最多 500 字";
      return;
    }
    errorLine.textContent = "";
    submitBtn.disabled = true;
    submitBtn.textContent = "正在阅读论文…";
    const paperIds = selectedIds();
    try {
      const result = await post("/api/v1/batches/" + encodeURIComponent(batchId) + "/qa", {
        question,
        paper_ids: paperIds,
        session_id: sessionId,
        mode: "model",
      }, { timeout: 300000 });
      resultArea.replaceChildren(renderResult(result, batchId));
      refreshCapability();
    } catch (error) {
      if (error.code === "E_OUT_OF_SCOPE") {
        resultArea.replaceChildren(
          el("div", { class: "panel" }, [
            el("div", { class: "panel-head" }, [el("h2", { text: "超出能力范围" })]),
            el("div", { class: "panel-body" }, [
              el("p", { text: "本工具只做问答与结构化整理，不生成、续写、翻译或润色论文正文。" }),
              el("p", { class: "small muted", text: describeError(error) }),
            ]),
          ])
        );
      } else {
        resultArea.replaceChildren(errorState(error, { onRetry: ask }));
        toastError(error);
      }
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "提问";
    }
  };
  submitBtn.addEventListener("click", ask);
  textarea.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      ask();
    }
  });

  const showRecords = async () => {
    const body = el("div", { class: "stack" }, [el("p", { class: "loading", text: "加载中…" })]);
    const closeBtn = el("button", { class: "btn", type: "button", text: "关闭" });
    const dialog = openDialog("问答记录", body, [closeBtn]);
    closeBtn.addEventListener("click", () => dialog.close());
    try {
      const data = await get(
        "/api/v1/batches/" + encodeURIComponent(batchId) + "/qa/records?limit=50"
      );
      body.replaceChildren();
      if (!(data.items || []).length) {
        body.appendChild(el("p", { class: "muted", text: "暂无问答记录。" }));
        return;
      }
      const list = el("div", { class: "list" });
      data.items.forEach((record) => {
        list.appendChild(
          el("div", { class: "list-item" }, [
            el("div", { class: "list-main" }, [
              el("div", { class: "list-title", text: record.question || "（空问题）" }),
              el("div", { class: "list-meta" }, [
                el("span", { text: fmtStatus(record.determination || "completed") }),
                el("span", { text: "引用 " + (record.citation_count || 0) + " 条" }),
                el("span", { text: fmtTime(record.occurred_at) }),
              ]),
            ]),
          ])
        );
      });
      body.appendChild(list);
    } catch (error) {
      body.replaceChildren(errorState(error, { onRetry: showRecords }));
    }
  };
  recordsBtn.addEventListener("click", showRecords);

  page.appendChild(
    el("div", { class: "panel" }, [
      el("div", { class: "panel-head" }, [el("h2", { text: "提问" })]),
      el("div", { class: "panel-body stack" }, [
        el("label", { class: "field" }, [
          el("span", { class: "field-label", text: "问题（1–500 字）" }),
          textarea,
          el("div", { class: "row" }, [counter, errorLine]),
        ]),
        el("div", { class: "field" }, [
          el("span", { class: "field-label", text: "提问域（不勾选即覆盖全部可提问论文）" }),
          el("div", { class: "check-list" }, checks.map((item) => item.node)),
        ]),
        el("div", { class: "row" }, [submitBtn, recordsBtn]),
      ]),
    ])
  );
  page.appendChild(resultArea);
  const agentAnswer = ctx.workspace && ctx.workspace.agentResults && ctx.workspace.agentResults.qa;
  if (agentAnswer) resultArea.replaceChildren(renderResult(agentAnswer, batchId));
  return () => {
    // r11：解绑批次级状态监听（视图销毁时停止写入）
    if (typeof unbindDraft === "function") unbindDraft();
    if (typeof unbindChecks === "function") unbindChecks();
  };
}
