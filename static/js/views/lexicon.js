import { el } from "../dom.js";
import { del, describeError, get, patch, post } from "../api.js";
import { confirmDialog, openDialog } from "../components/confirm.js";
import { emptyState, errorState } from "../components/empty.js";
import { toastError, toastSuccess, toastWarn } from "../components/toast.js";
import { fmtTime } from "../fmt.js";

const SUB_TEXT = {
  LEXICON_EMPTY: "中文侧与英文侧均不得为空",
  LEXICON_LEN: "单侧不超过 40 字符，英文最多 8 个表述",
  LEXICON_LANG_PAIR: "中文侧须含中文，英文侧不得含中文",
  LEXICON_FULL: "已达词条上限（2000），请先清理",
  LEXICON_CONFLICT: "中文侧与已有词条重复",
};

const SIDE_CHARS = 40;
const EN_MAX = 8;

function errorText(error) {
  const detail = error && error.detail;
  const sub = detail && typeof detail === "object" ? detail.sub : null;
  if (sub && SUB_TEXT[sub]) return SUB_TEXT[sub];
  return describeError(error);
}

function hasCjk(value) {
  return /[\u4e00-\u9fff]/.test(value);
}

function splitEnglish(value) {
  return String(value || "")
    .split(/[\n,，;；]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function validate(zh, enList) {
  if (!zh || !enList.length) return SUB_TEXT.LEXICON_EMPTY;
  if (
    zh.length > SIDE_CHARS ||
    enList.length > EN_MAX ||
    enList.some((item) => item.length > SIDE_CHARS)
  ) {
    return SUB_TEXT.LEXICON_LEN;
  }
  if (!hasCjk(zh) || enList.some((item) => hasCjk(item))) {
    return SUB_TEXT.LEXICON_LANG_PAIR;
  }
  return "";
}

function entryForm(entry, onSubmit) {
  const zhInput = el("input", {
    class: "input",
    type: "text",
    placeholder: "中文侧，例如 举证责任",
    value: entry ? entry.zh : "",
  });
  const enArea = el(
    "textarea",
    {
      class: "input",
      rows: "3",
      placeholder: "英文侧，每行一个，最多 8 项",
    },
    (entry && entry.en ? entry.en.join("\n") : "") || ""
  );
  const noteInput = el("input", {
    class: "input",
    type: "text",
    placeholder: "备注（可选，仅本机可见）",
    value: (entry && entry.note) || "",
  });
  const hint = el("div", { class: "small muted" });
  const submitBtn = el("button", {
    class: "btn btn-primary",
    type: "button",
    text: entry ? "保存修改" : "新增词条",
  });
  submitBtn.addEventListener("click", async () => {
    const zh = zhInput.value.trim();
    const enList = splitEnglish(enArea.value);
    const message = validate(zh, enList);
    if (message) {
      hint.textContent = message;
      return;
    }
    submitBtn.disabled = true;
    try {
      const payload = { zh, en: enList, note: noteInput.value.trim() || "" };
      const data = entry
        ? await patch("/api/v1/settings/lexicon/entries/" + encodeURIComponent(entry.entry_id), payload)
        : await post("/api/v1/settings/lexicon/entries", payload);
      onSubmit(data);
    } catch (error) {
      hint.textContent = errorText(error);
    } finally {
      submitBtn.disabled = false;
    }
  });
  const form = el("div", { class: "stack" }, [
    el("label", { class: "field" }, [
      el("span", { class: "field-label", text: "中文侧（必填，1–40 字）" }),
      zhInput,
    ]),
    el("label", { class: "field" }, [
      el("span", { class: "field-label", text: "英文侧（必填，1–8 项，每项 ≤40 字符）" }),
      enArea,
    ]),
    el("label", { class: "field" }, [
      el("span", { class: "field-label", text: "备注（可选）" }),
      noteInput,
    ]),
    hint,
  ]);
  return { form, submitBtn, hint, zhInput, enArea, noteInput };
}

export async function mount(container) {
  const page = el("section", { class: "stack" });
  container.replaceChildren(page);
  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "术语表" }),
        el(
          "p",
          {
            class: "page-sub",
            text: "维护本机中英术语对照；保存后对新提问立即生效，历史问答记录不受影响。",
          }
        ),
      ]),
    ])
  );

  const createPanel = el("div", { class: "panel" }, [
    el("div", { class: "panel-head" }, [el("h2", { text: "新增词条" })]),
  ]);
  const listPanel = el("div", { class: "panel" }, [
    el("div", { class: "panel-head" }, [el("h2", { class: "grow", text: "词条列表" })]),
  ]);
  page.appendChild(createPanel);
  page.appendChild(listPanel);

  const sourceSelect = el("select", { class: "select" }, [
    el("option", { value: "", text: "全部来源" }),
    el("option", { value: "builtin", text: "内置词条" }),
    el("option", { value: "user", text: "用户词条" }),
  ]);
  const keywordInput = el("input", {
    class: "input",
    type: "text",
    placeholder: "中英双侧关键词，≤40 字",
    maxlength: "40",
  });
  const searchBtn = el("button", { class: "btn", type: "button", text: "检索" });

  let state = { items: [], total: 0, by_source: {}, version: 0, limits: {} };

  const load = async () => {
    try {
      const params = new URLSearchParams();
      if (sourceSelect.value) params.set("source", sourceSelect.value);
      const keyword = keywordInput.value.trim();
      if (keyword) params.set("q", keyword);
      params.set("limit", "200");
      const data = await get("/api/v1/settings/lexicon?" + params.toString());
      state = data;
      renderList();
    } catch (error) {
      listPanel.replaceChildren(
        el("div", { class: "panel-head" }, [el("h2", { class: "grow", text: "词条列表" })]),
        errorState(error, { onRetry: load })
      );
    }
  };

  const renderList = () => {
    const limits = state.limits || {};
    const bySource = state.by_source || {};
    const list = el("div", { class: "list" });
    if (!state.items.length) {
      list.appendChild(
        emptyState({ title: "暂无词条", text: "在上方新增词条，或调整来源与关键词筛选。" })
      );
    }
    state.items.forEach((entry) => {
      const isUser = (entry.source || "user") === "user";
      const actions = el("div", { class: "row" });
      if (isUser) {
        const editBtn = el("button", { class: "btn btn-sm", type: "button", text: "编辑" });
        editBtn.addEventListener("click", () => openEditor(entry));
        const deleteBtn = el("button", {
          class: "btn btn-sm btn-danger",
          type: "button",
          text: "删除",
        });
        deleteBtn.addEventListener("click", () => removeEntry(entry));
        actions.appendChild(editBtn);
        actions.appendChild(deleteBtn);
      }
      list.appendChild(
        el("div", { class: "list-item" }, [
          el("div", { class: "list-main" }, [
            el("div", { class: "list-title", text: entry.zh }),
            el("div", { class: "list-meta" }, [
              el("span", { text: (entry.en || []).join(" / ") || "—" }),
              el("span", {
                class: "badge " + (isUser ? "badge-readable" : "badge-invalidated"),
                text: isUser ? "用户词条" : "内置词条",
              }),
              entry.shadowed_builtin ? el("span", { class: "small", text: "覆盖内置词条" }) : null,
              el("span", { class: "mono", text: entry.entry_id }),
              el("span", { text: "更新 " + fmtTime(entry.updated_at) }),
            ]),
            entry.note ? el("div", { class: "small muted wrap-any", text: entry.note }) : null,
          ]),
          actions,
        ])
      );
    });

    listPanel.replaceChildren(
      el("div", { class: "panel-head" }, [
        el("h2", { class: "grow", text: "词条列表" }),
        el("span", {
          class: "small muted",
          text:
            "共 " +
            state.total +
            " 条（内置 " +
            (bySource.builtin || 0) +
            " / 用户 " +
            (bySource.user || 0) +
            "） · 版本 v" +
            state.version +
            " · 上限 " +
            (limits.user_max || 2000) +
            " / " +
            (limits.builtin_max || 2000),
        }),
      ]),
      el("div", { class: "panel-body stack" }, [
        el("div", { class: "filter-row" }, [sourceSelect, keywordInput, searchBtn]),
        state.conflict_hint && state.conflict_hint.length
          ? el("p", {
              class: "small",
              text: "有 " + state.conflict_hint.length + " 条用户词条与内置词条冲突，已按用户词条生效。",
            })
          : null,
        list,
      ])
    );
  };

  const openEditor = (entry) => {
    const formParts = entryForm(entry, (data) => {
      dialog.close();
      toastSuccess("已保存，下一次提问立即生效（v" + data.version + "）");
      load();
    });
    const cancelBtn = el("button", { class: "btn", type: "button", text: "取消" });
    const dialog = openDialog("编辑词条", [formParts.form], [cancelBtn, formParts.submitBtn]);
    cancelBtn.addEventListener("click", () => dialog.close());
  };

  const removeEntry = async (entry) => {
    const ok = await confirmDialog({
      title: "删除词条",
      message: "将删除「" + entry.zh + "」。删除后该词条不再参与下次提问。",
      confirmText: "删除",
      danger: true,
    });
    if (!ok) return;
    try {
      await del(
        "/api/v1/settings/lexicon/entries/" + encodeURIComponent(entry.entry_id) + "?confirm=true"
      );
      toastSuccess("词条已删除");
      await load();
    } catch (error) {
      toastError(error);
    }
  };

  const created = entryForm(null, (data) => {
    toastSuccess("已保存，下一次提问立即生效（v" + data.version + "）");
    created.zhInput.value = "";
    created.enArea.value = "";
    created.noteInput.value = "";
    created.hint.textContent = "";
    load();
  });

  createPanel.appendChild(
    el("div", { class: "panel-body stack" }, [
      created.form,
      el("div", { class: "row" }, [created.submitBtn]),
      el("p", {
        class: "small muted",
        text: "内置词条只读；如需覆盖，可新增同中文侧的用户词条。",
      }),
    ])
  );

  searchBtn.addEventListener("click", load);
  keywordInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      load();
    }
  });
  sourceSelect.addEventListener("change", load);

  await load();
  return null;
}