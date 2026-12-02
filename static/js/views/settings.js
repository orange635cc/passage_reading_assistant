import { el } from "../dom.js";
import {
  del,
  get,
  patch,
  post,
  put,
  describeError,
  updateTranslationSettings,
} from "../api.js";
import { bus } from "../context.js";
import { confirmDialog } from "../components/confirm.js";
import { errorState } from "../components/empty.js";
import { toastError, toastSuccess, toastWarn } from "../components/toast.js";
import { fmtCapability, fmtDegradedReason, fmtMode, fmtTime } from "../fmt.js";

export async function mount(container) {
  const page = el("section", { class: "stack" });
  container.replaceChildren(page);
  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "运行设置" }),
        el("p", { class: "page-sub", text: "默认离线运行；仅在明确开启并配置本地模型服务时才可能外发问题文本。" }),
      ]),
    ])
  );

  const runtimePanel = el("div", { class: "panel" });
  const modelPanel = el("div", { class: "panel" });
  const translationPanel = el("div", { class: "panel" });
  const agentPanel = el("div", { class: "panel" });
  page.appendChild(runtimePanel);
  page.appendChild(translationPanel);
  page.appendChild(modelPanel);
  page.appendChild(agentPanel);

  const renderAgentPanel = async () => {
    agentPanel.replaceChildren();
    agentPanel.appendChild(el("h2", { text: "阅读助手 Agent（统一编排）" }));
    try {
      const info = await get("/api/v1/agent");
      const judge = info.intent_judge || {};
      const limitations = (judge.limitations || []).map((item) =>
        el("li", { text: item })
      );
      agentPanel.appendChild(
        el("div", { class: "stack" }, [
          el("p", { text: (judge.note || "意图判断：规则模式") + (info.enabled ? "" : "（Agent 已停用，前端自动回退直连接口）") }),
          limitations.length
            ? el("ul", { class: "small muted" }, limitations)
            : null,
        ])
      );
    } catch (error) {
      agentPanel.appendChild(
        el("p", { class: "small muted", text: "Agent 元信息不可用：" + describeError(error) })
      );
    }
  };
  renderAgentPanel();

  let settings = null;
  let capability = null;

  const renderRuntime = () => {
    runtimePanel.replaceChildren();
    if (!settings) return;
    const cross = capability ? capability.cross_lingual || {} : {};
    const lexicon = capability ? capability.lexicon || {} : {};
    const toggleBtn = el("button", {
      class: settings.offline ? "btn btn-primary" : "btn",
      type: "button",
      text: settings.offline ? "开启中 · 点击关闭" : "已关闭 · 点击开启",
    });
    toggleBtn.addEventListener("click", async () => {
      if (settings.offline) {
        const ok = await confirmDialog({
          title: "关闭离线开关",
          message:
            "关闭后，在已配置并测试成功的前提下，问题文本与命中片段可能被发送到本地模型服务；不会发送文件名、本机路径与整篇正文。",
          confirmText: "关闭离线开关",
          danger: true,
        });
        if (!ok) return;
        try {
          const data = await patch("/api/v1/settings", { offline: false, confirm: true });
          toastSuccess("离线开关已关闭", data.notice || "");
          await load();
        } catch (error) {
          toastError(error);
        }
      } else {
        try {
          await patch("/api/v1/settings", { offline: true });
          toastSuccess("已恢复离线运行");
          await load();
        } catch (error) {
          toastError(error);
        }
      }
    });

    runtimePanel.appendChild(
      el("div", { class: "panel-head" }, [
        el("h2", { class: "grow", text: "运行状态" }),
        el("span", { class: "badge badge-mode", text: fmtMode(settings.mode) }),
      ])
    );
    runtimePanel.appendChild(
      el("div", { class: "panel-body stack" }, [
        el("dl", { class: "kv" }, [
          el("dt", { text: "离线开关" }),
          el("dd", { text: settings.offline ? "开启（不发外网请求）" : "关闭" }),
          el("dt", { text: "运行模式" }),
          el("dd", { text: fmtMode(settings.mode) }),
          el("dt", { text: "服务版本" }),
          el("dd", { class: "mono", text: settings.version || "—" }),
          el("dt", { text: "静态资源版本" }),
          el("dd", { class: "mono", text: settings.static_version || "—" }),
          el("dt", { text: "服务连通" }),
          el("dd", { text: "正常（本机回环）" }),
          el("dt", { text: "单批次论文上限" }),
          el("dd", { text: String(settings.limits.max_batch_papers) + " 篇" }),
          el("dt", { text: "跨语言能力" }),
          el("dd", { text: capability ? fmtCapability(cross.level) : "—" }),
          el("dt", { text: "术语表规模" }),
          el("dd", {
            text: capability
              ? "术语表 " +
                (lexicon.total || 0) +
                " 条（内置 " +
                (lexicon.builtin || 0) +
                " / 用户 " +
                (lexicon.user || 0) +
                "）"
              : "—",
          }),
        ]),
        capability && capability.notice
          ? el("p", { class: "small muted wrap-any", text: capability.notice })
          : null,
        el("div", { class: "row" }, [toggleBtn]),
      ])
    );
  };

  const renderModel = () => {
    modelPanel.replaceChildren();
    if (!settings) return;
    const model = settings.model || {};
    const addressInput = el("input", {
      class: "input",
      type: "text",
      placeholder: "例如 http://127.0.0.1:11434",
      value: "",
    });
    const credentialInput = el("input", {
      class: "input",
      type: "password",
      placeholder: model.has_credential ? "已保存凭证，留空表示不修改" : "填写凭证（仅保存在本机）",
      autocomplete: "off",
    });
    const modelInput = el("input", { class: "input", type: "text", placeholder: "模型名称（可选）" });
    const saveBtn = el("button", { class: "btn btn-primary", type: "button", text: "保存配置" });
    const testBtn = el("button", { class: "btn", type: "button", text: "测试连接" });
    const deleteBtn = el("button", { class: "btn btn-danger", type: "button", text: "删除配置" });
    const hint = el("div", { class: "small muted" });

    if (settings.offline) {
      testBtn.disabled = true;
      hint.textContent = "离线开关开启时禁止测试连接，也不会发起任何网络请求。";
    } else if (!model.configured) {
      testBtn.disabled = true;
      hint.textContent = "请先保存模型地址后再测试连接。";
    }

    saveBtn.addEventListener("click", async () => {
      const address = addressInput.value.trim() || model.address_masked;
      if (!address) {
        toastWarn("请填写模型地址");
        return;
      }
      try {
        await put("/api/v1/settings/model", {
          address,
          credential: credentialInput.value || undefined,
          model: modelInput.value.trim() || undefined,
        });
        toastSuccess("模型配置已保存");
        credentialInput.value = "";
        await load();
      } catch (error) {
        toastError(error);
      }
    });

    testBtn.addEventListener("click", async () => {
      testBtn.disabled = true;
      try {
        const result = await post("/api/v1/settings/model/test", {});
        if (result.ok) {
          toastSuccess("连接成功");
        } else {
          toastWarn("连接失败", result.message || "");
        }
        await load();
      } catch (error) {
        toastError(error);
      } finally {
        testBtn.disabled = false;
      }
    });

    deleteBtn.addEventListener("click", async () => {
      const ok = await confirmDialog({
        title: "删除模型配置",
        message: "将清除模型地址、凭证与最近测试结果，并立即回落到检索摘录模式。",
        confirmText: "删除",
        danger: true,
      });
      if (!ok) return;
      try {
        await del("/api/v1/settings/model", {});
        toastSuccess("模型配置已删除，已回落检索摘录模式");
        await load();
      } catch (error) {
        toastError(error);
      }
    });

    const lastTest = model.last_test
      ? el("div", { class: "small muted" }, [
          el("span", { text: model.last_test.ok ? "最近测试：成功" : "最近测试：失败" }),
          el("span", { text: " · " + fmtTime(model.last_test.at) }),
          model.last_test.message
            ? el("div", { class: "wrap-any", text: model.last_test.message })
            : null,
        ])
      : el("div", { class: "small muted", text: "尚无测试记录" });

    modelPanel.appendChild(
      el("div", { class: "panel-head" }, [
        el("h2", { class: "grow", text: "可选模型服务" }),
        el("span", {
          class: "badge " + (model.enabled ? "badge-readable" : "badge-invalidated"),
          text: model.enabled ? "已启用" : "未启用",
        }),
      ])
    );
    modelPanel.appendChild(
      el("div", { class: "panel-body stack" }, [
        el("dl", { class: "kv" }, [
          el("dt", { text: "地址" }),
          el("dd", { class: "mono", text: model.address_masked || "未配置" }),
          el("dt", { text: "凭证" }),
          el("dd", { class: "mono", text: model.credential_masked || "未配置" }),
          el("dt", { text: "模型名" }),
          el("dd", { text: model.model || "未配置" }),
        ]),
        el("label", { class: "field" }, [
          el("span", { class: "field-label", text: "模型地址" }),
          addressInput,
        ]),
        el("div", { class: "form-grid" }, [
          el("label", { class: "field" }, [
            el("span", { class: "field-label", text: "凭证（永不回显明文）" }),
            credentialInput,
          ]),
          el("label", { class: "field" }, [
            el("span", { class: "field-label", text: "模型名称" }),
            modelInput,
          ]),
        ]),
        el("div", { class: "row" }, [saveBtn, testBtn, deleteBtn]),
        hint,
        lastTest,
      ])
    );
  };

  const renderTranslation = () => {
    translationPanel.replaceChildren();
    if (!settings) return;
    const block = capability && capability.translation ? capability.translation : {};
    const limits = block.limits || {};
    const enabled = Boolean(settings.translation_enabled);
    const toggle = el("input", {
      type: "checkbox",
      class: "switch-input",
      checked: enabled,
      "aria-label": "双语输出开关",
    });
    const hint = el("span", {
      class: "small muted wrap-any",
      text: enabled
        ? block.available
          ? "可用：译文按需生成，命中缓存时即时展示；原文始终保真。"
          : "暂不可用：" +
            (fmtDegradedReason(block.degraded_reason) || "原因未知") +
            "，当前仅展示原文。"
        : "已关闭：不生成译文、不读取译文缓存，界面仅显示原文。",
    });
    toggle.addEventListener("change", async () => {
      const next = toggle.checked;
      if (!next) {
        const ok = await confirmDialog({
          title: "关闭双语输出",
          message:
            "关闭后不再生成译文，也不再读取译文缓存；已生成的译文会被隐藏，但不会从磁盘删除。",
          confirmText: "关闭双语输出",
          danger: true,
        });
        if (!ok) {
          toggle.checked = true;
          return;
        }
      }
      try {
        await updateTranslationSettings(next, true);
        toastSuccess(next ? "已开启双语输出" : "已关闭双语输出");
        await load();
      } catch (error) {
        toggle.checked = !next;
        toastError(error);
      }
    });
    const limitText = (value, unit) =>
      value === undefined || value === null ? "—" : String(value) + " " + unit;

    translationPanel.appendChild(
      el("div", { class: "panel-head" }, [
        el("h2", { class: "grow", text: "双语输出" }),
        el("span", {
          class: "badge " + (enabled ? "badge-readable" : "badge-invalidated"),
          text: enabled ? "已开启" : "已关闭",
        }),
      ])
    );
    translationPanel.appendChild(
      el("div", { class: "panel-body stack" }, [
        el("label", { class: "check-item" }, [
          toggle,
          el("span", {
            text: "为非中文论文生成中文译文（原文保真，引用以原文为准）",
          }),
        ]),
        hint,
        el("dl", { class: "kv" }, [
          el("dt", { text: "单条译文上限" }),
          el("dd", { text: limitText(limits.item, "字") }),
          el("dt", { text: "答案要点总额" }),
          el("dd", { text: limitText(limits.answer, "字") }),
          el("dt", { text: "引用译文总额" }),
          el("dd", { text: limitText(limits.citation, "字") }),
          el("dt", { text: "单张速读卡" }),
          el("dd", { text: limitText(limits.card, "字") }),
          el("dt", { text: "单张对比表" }),
          el("dd", { text: limitText(limits.table, "字") }),
          el("dt", { text: "单次补译累计" }),
          el("dd", {
            text:
              limitText(limits.task_chars, "字") +
              " / " +
              limitText(limits.task_calls, "次外发"),
          }),
          el("dt", { text: "单次请求上限" }),
          el("dd", { text: limitText(limits.request_chars, "字") }),
          el("dt", { text: "单段切分上限" }),
          el("dd", { text: limitText(limits.segment_chars, "字") }),
        ]),
        el("p", {
          class: "small muted",
          text: "机器翻译仅辅助理解；引用、导出与复制始终使用原文。",
        }),
      ])
    );
  };

  const load = async () => {
    try {
      const [nextSettings, nextCapability] = await Promise.all([
        get("/api/v1/settings"),
        get("/api/v1/capabilities").catch(() => null),
      ]);
      settings = nextSettings;
      capability = nextCapability;
      renderRuntime();
      renderTranslation();
      renderModel();
      bus.refreshStatus();
    } catch (error) {
      runtimePanel.replaceChildren(errorState(error, { onRetry: load }));
      translationPanel.replaceChildren();
      modelPanel.replaceChildren();
    }
  };

  await load();
  return null;
}