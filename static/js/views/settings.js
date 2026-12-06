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
import { PROVIDERS, getProvider, completeEndpoint } from "../model_providers.js";

export async function mount(container) {
  const page = el("section", { class: "stack" });
  container.replaceChildren(page);
  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "运行设置" }),
        el("p", { class: "page-sub", text: "配置模型后，由模型阅读论文、回答问题并生成总结。原始 PDF 和阅读结果保存在本地。" }),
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
            "允许模型连接后，问题和所选论文的解析正文会发送到你配置的模型服务，用于阅读与总结；不发送本机路径或原始 PDF 文件。",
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

  const REASON_TEXT = {
    empty: "请输入模型地址",
    invalid: "地址格式不合法，请填写完整的 http(s) 地址",
    scheme: "仅支持 http 或 https 地址",
  };

  const fallbackProvider = () => ({
    id: "custom",
    name: "自定义供应商",
    baseUrl: "",
    authHint: "",
    models: [],
  });

  const safeProvider = (id) => {
    try {
      return getProvider(id) || fallbackProvider();
    } catch (error) {
      return fallbackProvider();
    }
  };

  const renderModel = () => {
    modelPanel.replaceChildren();
    if (!settings) return;
    const model = settings.model || {};

    let providers = [];
    try {
      providers = Array.isArray(PROVIDERS) ? PROVIDERS : [];
    } catch (error) {
      providers = [];
    }
    const templateOk = providers.length > 0;

    const providerSelect = el("select", {
      class: "input",
      id: "model-provider",
      "aria-label": "模型供应商",
    });
    providerSelect.appendChild(el("option", { value: "", text: "选择供应商（可选）" }));
    if (templateOk) {
      providers.forEach((provider) => {
        providerSelect.appendChild(el("option", { value: provider.id, text: provider.name }));
      });
    } else {
      providerSelect.disabled = true;
      providerSelect.appendChild(el("option", { value: "", text: "供应商模板不可用，请手填" }));
    }

    const addressInput = el("input", {
      class: "input",
      type: "text",
      id: "model-address",
      placeholder: model.configured
        ? "已保存地址 " + model.address_masked + "（出于安全不回显，修改请重新填写）"
        : "例如 https://api.deepseek.com",
      value: "",
    });
    const endpointPreview = el("div", {
      class: "endpoint-preview",
      "aria-live": "polite",
      text: "填写地址后将自动补齐 /chat/completions。",
    });
    const authHint = el("span", {
      class: "auth-hint small muted",
      text: "选择供应商后可自动带出默认地址与鉴权方式；也可直接手填。",
    });
    const catalogSelect = el("select", {
      class: "input",
      id: "model-catalog",
      "aria-label": "预置模型清单",
    });
    const credentialInput = el("input", {
      class: "input",
      type: "password",
      placeholder: model.has_credential ? "已保存凭证，留空表示不修改" : "填写凭证（仅保存在本机）",
      autocomplete: "off",
    });
    const modelInput = el("input", {
      class: "input",
      type: "text",
      id: "model-name",
      placeholder: model.model ? "当前：" + model.model + "（可手填覆盖）" : "模型名称（可手填）",
      value: "",
    });
    const saveBtn = el("button", { class: "btn btn-primary", type: "button", text: "保存配置" });
    const testBtn = el("button", { class: "btn", type: "button", text: "测试连接" });
    const deleteBtn = el("button", { class: "btn btn-danger", type: "button", text: "删除配置" });
    const hint = el("div", { class: "small muted" });

    const fillCatalog = (provider) => {
      const models = Array.isArray(provider.models) ? provider.models : [];
      catalogSelect.replaceChildren();
      catalogSelect.appendChild(
        el("option", {
          value: "",
          text: models.length ? "从清单选择（可选）" : "无预置清单，可手填",
        })
      );
      models.forEach((name) => {
        catalogSelect.appendChild(el("option", { value: name, text: name }));
      });
      catalogSelect.appendChild(el("option", { value: "__custom__", text: "自定义…" }));
      catalogSelect.disabled = models.length === 0;
    };

    const updateAuthHint = (provider) => {
      authHint.textContent =
        provider.id === "custom" || !provider.authHint
          ? "自定义供应商：请按厂商文档填写地址与凭证。"
          : "鉴权方式：" + provider.authHint;
    };

    const updatePreview = () => {
      const raw = addressInput.value.trim();
      endpointPreview.classList.remove("is-error");
      if (!raw) {
        endpointPreview.textContent = model.configured
          ? "已保存地址不回显；填写新地址后将在此展示补齐结果。"
          : "填写地址后将自动补齐 /chat/completions。";
        return;
      }
      const result = completeEndpoint(raw);
      if (result.ok) {
        endpointPreview.textContent = result.appended
          ? "将请求：" + result.value + "（已自动补齐 /chat/completions）"
          : "将请求：" + result.value + "（已是完整端点）";
      } else {
        endpointPreview.classList.add("is-error");
        endpointPreview.textContent =
          "地址无效：" + (REASON_TEXT[result.reason] || "模型地址不合法");
      }
    };

    const applyProvider = (id) => {
      const provider = safeProvider(id);
      if (provider.baseUrl) {
        addressInput.value = provider.baseUrl;
      }
      fillCatalog(provider);
      updateAuthHint(provider);
      updatePreview();
    };

    providerSelect.addEventListener("change", () => {
      if (!providerSelect.value) return;
      applyProvider(providerSelect.value);
    });
    addressInput.addEventListener("input", updatePreview);
    catalogSelect.addEventListener("change", () => {
      const value = catalogSelect.value;
      if (!value) return;
      if (value === "__custom__") {
        catalogSelect.value = "";
        modelInput.focus();
        return;
      }
      modelInput.value = value;
    });
    modelInput.addEventListener("input", () => {
      const value = modelInput.value.trim();
      const options = Array.from(catalogSelect.options || []);
      const known = options.some((option) => option.value === value && value !== "");
      catalogSelect.value = value ? (known ? value : "__custom__") : "";
    });

    fillCatalog(safeProvider(""));
    updatePreview();
    if (!templateOk) {
      authHint.textContent = "供应商清单不可用，可手动填写地址与模型名。";
    }

    if (settings.offline) {
      testBtn.disabled = true;
      hint.textContent = "离线开关开启时禁止测试连接，也不会发起任何网络请求。";
    } else if (!model.configured) {
      testBtn.disabled = true;
      hint.textContent = "请先保存模型地址后再测试连接。";
    } else {
      hint.textContent = "出于安全，已保存的地址与凭证不回显；修改配置请重新填写地址。";
    }

    saveBtn.addEventListener("click", async () => {
      const raw = addressInput.value.trim();
      if (!raw) {
        toastWarn(
          model.configured
            ? "已保存地址不回显，修改配置请重新填写模型地址"
            : "请填写模型地址"
        );
        addressInput.focus();
        return;
      }
      const result = completeEndpoint(raw);
      if (!result.ok) {
        updatePreview();
        toastWarn(REASON_TEXT[result.reason] || "模型地址不合法");
        return;
      }
      try {
        await put("/api/v1/settings/model", {
          address: result.value,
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
        message: "将清除模型地址、凭证与最近测试结果。重新配置前，无法生成新的论文回答、速读卡和比较。",
        confirmText: "删除",
        danger: true,
      });
      if (!ok) return;
      try {
        await del("/api/v1/settings/model", {});
        toastSuccess("模型配置已删除");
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
        el("div", { class: "model-provider-row" }, [
          el("label", { class: "field" }, [
            el("span", { class: "field-label", text: "模型供应商" }),
            providerSelect,
          ]),
        ]),
        authHint,
        el("label", { class: "field" }, [
          el("span", { class: "field-label", text: "模型地址" }),
          addressInput,
        ]),
        endpointPreview,
        el("label", { class: "field" }, [
          el("span", { class: "field-label", text: "预置模型" }),
          catalogSelect,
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
