// r14 L1：模型供应商模板与端点补齐纯函数断言（node --test，零依赖零构建）
import { test } from "node:test";
import assert from "node:assert/strict";

let storageCalls = 0;
global.window = {
  localStorage: {
    getItem() {
      storageCalls += 1;
      return null;
    },
    setItem() {
      storageCalls += 1;
    },
    removeItem() {
      storageCalls += 1;
    },
  },
};

const M = await import("../static/js/model_providers.js");
const { completeEndpoint, PROVIDERS, getProvider } = M;

test("completeEndpoint：六类地址补齐", () => {
  assert.deepEqual(completeEndpoint("https://api.deepseek.com"), {
    ok: true,
    value: "https://api.deepseek.com/chat/completions",
    appended: true,
  });
  assert.equal(completeEndpoint("https://api.openai.com/v1").value, "https://api.openai.com/v1/chat/completions");
  assert.equal(completeEndpoint("https://api.openai.com/v1/").value, "https://api.openai.com/v1/chat/completions");
  assert.equal(completeEndpoint("https://x.com/v1/chat/completions").value, "https://x.com/v1/chat/completions");
  assert.equal(completeEndpoint("https://x.com/v1/chat/completions/").value, "https://x.com/v1/chat/completions");
  assert.equal(
    completeEndpoint("https://open.bigmodel.cn/api/paas/v4").value,
    "https://open.bigmodel.cn/api/paas/v4/chat/completions"
  );
  assert.equal(
    completeEndpoint("https://dashscope.aliyuncs.com/compatible-mode/v1").value,
    "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
  );
});

test("completeEndpoint：完整端点原样且 appended=false", () => {
  const r = completeEndpoint("https://x.com/chat/completions");
  assert.equal(r.ok, true);
  assert.equal(r.value, "https://x.com/chat/completions");
  assert.equal(r.appended, false);
});

test("completeEndpoint：非法输入 ok=false 且 reason 正确", () => {
  assert.equal(completeEndpoint("").ok, false);
  assert.equal(completeEndpoint("   ").ok, false);
  assert.equal(completeEndpoint("abc").reason, "invalid");
  assert.equal(completeEndpoint("ftp://x.com").reason, "scheme");
  assert.equal(completeEndpoint("javascript:alert(1)").reason, "scheme");
});

test("completeEndpoint：空值类型安全", () => {
  for (const value of [null, undefined]) {
    const r = completeEndpoint(value);
    assert.equal(r.ok, false);
    assert.equal(r.reason, "empty");
  }
  assert.equal(completeEndpoint(0).ok, false);
});

test("completeEndpoint：幂等（二次调用值不变且不追加）", () => {
  const first = completeEndpoint("https://api.deepseek.com");
  const second = completeEndpoint(first.value);
  assert.equal(second.value, first.value);
  assert.equal(second.appended, false);
});

test("completeEndpoint：丢弃 query 与 hash", () => {
  const r = completeEndpoint("https://x.com/v1?k=1#h");
  assert.equal(r.value, "https://x.com/v1/chat/completions");
});

test("completeEndpoint：不修改入参对象且不触碰 localStorage", () => {
  storageCalls = 0;
  const r = completeEndpoint("https://api.deepseek.com/");
  assert.equal(r.value, "https://api.deepseek.com/chat/completions");
  assert.equal(storageCalls, 0);
});

test("PROVIDERS：五个预置供应商 + 自定义，字段受控且无凭据", () => {
  const ids = PROVIDERS.map((item) => item.id);
  for (const id of ["deepseek", "zhipu", "openai", "qwen", "moonshot", "custom"]) {
    assert.ok(ids.includes(id), "缺少供应商: " + id);
  }
  for (const item of PROVIDERS) {
    assert.deepEqual(Object.keys(item).sort(), ["authHint", "baseUrl", "id", "models", "name"]);
    assert.equal(Array.isArray(item.models), true);
  }
  const serialized = JSON.stringify(PROVIDERS);
  assert.equal(/api[_-]?key|token|password|credential|authorization|secret/i.test(serialized), false);
});

test("getProvider：已知返回对应项，未知/空/非字符串回退 custom", () => {
  assert.equal(getProvider("deepseek").id, "deepseek");
  assert.equal(getProvider("zhipu").id, "zhipu");
  assert.equal(getProvider("unknown").id, "custom");
  assert.equal(getProvider(undefined).id, "custom");
  assert.equal(getProvider(null).id, "custom");
  assert.equal(getProvider(123).id, "custom");
});

test("getProvider：返回值修改不污染常量", () => {
  const provider = getProvider("deepseek");
  provider.name = "X";
  provider.models.push("hacked");
  assert.equal(getProvider("deepseek").name, "DeepSeek");
  assert.equal(getProvider("deepseek").models.includes("hacked"), false);
});