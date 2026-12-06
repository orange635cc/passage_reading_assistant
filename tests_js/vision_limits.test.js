import test from "node:test";
import assert from "node:assert/strict";

import {
  checkVisionLimits,
  MAX_VISION_PAGES,
  MAX_PAGE_BYTES,
  MAX_VISION_BODY_BYTES,
} from "../static/js/vision_parse.js";

// 构造「解码后恰好 n 字节」的无填充 base64 字符串（长度 = n*4/3）。
function base64OfBytes(bytes) {
  return "A".repeat(Math.ceil((bytes * 4) / 3));
}

function image(bytes, mime = "image/jpeg") {
  return { mime, data: base64OfBytes(bytes) };
}

test("常量默认值符合 spec 8.6-2", () => {
  assert.equal(MAX_VISION_PAGES, 2);
  assert.equal(MAX_PAGE_BYTES, 1.5 * 1024 * 1024);
  assert.equal(MAX_VISION_BODY_BYTES, 3 * 1024 * 1024);
});

test("空数组与非法入参均放行", () => {
  assert.equal(checkVisionLimits([]).ok, true);
  assert.equal(checkVisionLimits(null).ok, true);
  assert.equal(checkVisionLimits(undefined).ok, true);
});

test("单页恰好 1.5 MB 放行", () => {
  const result = checkVisionLimits([image(MAX_PAGE_BYTES)]);
  assert.equal(result.ok, true);
  assert.equal(result.code, "ok");
  assert.equal(result.pageBytes, MAX_PAGE_BYTES);
});

test("单页超过 1.5 MB 返回 page_too_large", () => {
  const result = checkVisionLimits([image(MAX_PAGE_BYTES + 4)]);
  assert.equal(result.ok, false);
  assert.equal(result.code, "page_too_large");
  assert.ok(result.pageBytes > MAX_PAGE_BYTES);
});

test("超过 2 页返回 too_many_pages", () => {
  const result = checkVisionLimits([image(10), image(10), image(10)]);
  assert.equal(result.ok, false);
  assert.equal(result.code, "too_many_pages");
});

test("请求体按 base64 实际长度累计，超过 3 MB 返回 body_too_large", () => {
  // 每页解码 1.2 MB（未超单页上限），两页 base64 共 3.2 MB → 超请求体预算。
  const result = checkVisionLimits([image(1200000), image(1200000)]);
  assert.equal(result.ok, false);
  assert.equal(result.code, "body_too_large");
  assert.ok(result.bodyBytes > MAX_VISION_BODY_BYTES);
  assert.ok(result.pageBytes <= MAX_PAGE_BYTES);
});

test("base64 长度按解码字节估算（忽略 = 填充）", () => {
  const noPad = checkVisionLimits([{ mime: "image/png", data: "QUJD" }]);
  const pad = checkVisionLimits([{ mime: "image/png", data: "QQ==" }]);
  assert.equal(noPad.ok, true);
  assert.equal(pad.ok, true);
  // 'QUJD' → 3 字节；'QQ==' → 1 字节；mime 为 image/png（9 字符）。
  assert.equal(noPad.bodyBytes, 4 + 128 + 9);
  assert.equal(pad.bodyBytes, 4 + 128 + 9);
  assert.equal(noPad.pageBytes, 3);
  assert.equal(pad.pageBytes, 1);
});

test("两页各 1.5 MB 时先过单页上限、再被请求体预算拦截", () => {
  const result = checkVisionLimits([image(MAX_PAGE_BYTES), image(MAX_PAGE_BYTES)]);
  assert.equal(result.ok, false);
  assert.equal(result.code, "body_too_large");
});