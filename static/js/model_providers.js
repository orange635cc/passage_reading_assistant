// r14 模型供应商模板与端点补齐纯函数（spec AR-58～AR-60、design 4.2/4.4.3）。
// 约束：仅前端静态常量，不含任何凭据；不读写 DOM/storage/网络；运行时拉取列为后续增强。

export const PROVIDERS = [
  {
    id: "deepseek",
    name: "DeepSeek",
    baseUrl: "https://api.deepseek.com",
    authHint: "Bearer 凭证（sk-…）",
    models: ["deepseek-chat", "deepseek-reasoner", "deepseek-flash"],
  },
  {
    id: "zhipu",
    name: "智谱 GLM",
    baseUrl: "https://open.bigmodel.cn/api/paas/v4",
    authHint: "API Key（Bearer）",
    models: ["glm-4.5", "glm-4.5-air", "glm-4-plus", "glm-4-flash"],
  },
  {
    id: "openai",
    name: "OpenAI 兼容",
    baseUrl: "https://api.openai.com/v1",
    authHint: "Bearer 凭证（sk-…）",
    models: ["gpt-4o", "gpt-4o-mini", "o3-mini"],
  },
  {
    id: "qwen",
    name: "通义千问",
    baseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    authHint: "DashScope API Key",
    models: ["qwen-plus", "qwen-max", "qwen-turbo"],
  },
  {
    id: "moonshot",
    name: "Kimi / Moonshot",
    baseUrl: "https://api.moonshot.cn/v1",
    authHint: "Bearer 凭证",
    models: ["moonshot-v1-8k", "moonshot-v1-32k", "moonshot-v1-128k"],
  },
  {
    id: "custom",
    name: "自定义供应商",
    baseUrl: "",
    authHint: "按厂商文档填写",
    models: [],
  },
];

const CUSTOM_PROVIDER = {
  id: "custom",
  name: "自定义供应商",
  baseUrl: "",
  authHint: "按厂商文档填写",
  models: [],
};

export const MODEL_CATALOG = PROVIDERS.reduce((catalog, provider) => {
  catalog[provider.id] = provider.models.slice();
  return catalog;
}, {});

function cloneProvider(provider) {
  return {
    id: provider.id,
    name: provider.name,
    baseUrl: provider.baseUrl,
    authHint: provider.authHint,
    models: provider.models.slice(),
  };
}

export function getProvider(id) {
  const found = PROVIDERS.find((provider) => provider.id === id);
  if (found) return cloneProvider(found);
  const fallback = PROVIDERS.find((provider) => provider.id === "custom") || CUSTOM_PROVIDER;
  return cloneProvider(fallback);
}

export function completeEndpoint(raw) {
  const value = String(raw ?? "").trim();
  if (!value) return { ok: false, reason: "empty", value };
  let url;
  try {
    url = new URL(value);
  } catch (error) {
    return { ok: false, reason: "invalid", value };
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    return { ok: false, reason: "scheme", value };
  }
  const path = url.pathname.replace(/\/+$/, "");
  let next = path;
  if (/\/chat\/completions$/i.test(path)) {
    next = path;
  } else if (path === "") {
    next = "/chat/completions";
  } else {
    next = path + "/chat/completions";
  }
  return { ok: true, value: url.origin + next, appended: next !== path };
}