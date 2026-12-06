import test from "node:test";
import assert from "node:assert/strict";

import {
  parseMathSegments,
  R16_VENDORED_MATH_ENABLED,
} from "../static/js/math_render.js";

function types(segments) {
  return segments.map((seg) => seg.type);
}

test("parseMathSegments 纯文本返回单个 text 片段", () => {
  const out = parseMathSegments("only plain text");
  assert.deepEqual(out, [{ type: "text", text: "only plain text" }]);
});

test("parseMathSegments 空输入返回空数组", () => {
  assert.deepEqual(parseMathSegments(""), []);
  assert.deepEqual(parseMathSegments(null), []);
});

test("parseMathSegments 行内 $...$ 切分", () => {
  const out = parseMathSegments("前 $a^2+b^2$ 后");
  assert.deepEqual(types(out), ["text", "inline", "text"]);
  assert.equal(out[0].text, "前 ");
  assert.equal(out[1].tex, "a^2+b^2");
  assert.equal(out[1].raw, "$a^2+b^2$");
  assert.equal(out[2].text, " 后");
});

test("parseMathSegments 块级 $$...$$ 切分", () => {
  const out = parseMathSegments("$$\\int_0^1 x\\,dx$$");
  assert.deepEqual(types(out), ["block"]);
  assert.equal(out[0].tex, "\\int_0^1 x\\,dx");
  assert.equal(out[0].raw, "$$\\int_0^1 x\\,dx$$");
});

test("parseMathSegments \\[...\\] 视为块级", () => {
  const out = parseMathSegments("见 \\[E=mc^2\\] 公式");
  assert.deepEqual(types(out), ["text", "block", "text"]);
  assert.equal(out[1].tex, "E=mc^2");
});

test("parseMathSegments \\(...\\) 视为行内", () => {
  const out = parseMathSegments("设 \\(x>0\\) 成立");
  assert.deepEqual(types(out), ["text", "inline", "text"]);
  assert.equal(out[1].tex, "x>0");
});

test("parseMathSegments $$ 优先于单个 $", () => {
  const out = parseMathSegments("$$a$$");
  assert.deepEqual(types(out), ["block"]);
  assert.equal(out[0].tex, "a");
});

test("parseMathSegments 未配对 $ 按原文保留", () => {
  const out = parseMathSegments("未配对 $x+y 继续");
  assert.deepEqual(types(out), ["text"]);
  assert.equal(out[0].text, "未配对 $x+y 继续");
});

test("parseMathSegments 空公式按原文保留", () => {
  assert.deepEqual(parseMathSegments("$$$$"), [{ type: "text", text: "$$$$" }]);
  assert.deepEqual(parseMathSegments("$ $"), [{ type: "text", text: "$ $" }]);
});

test("parseMathSegments 起始 $ 后空白不解析", () => {
  const out = parseMathSegments("$ x$");
  assert.deepEqual(types(out), ["text"]);
});

test("parseMathSegments 反斜杠转义的 $ 不解析", () => {
  const out = parseMathSegments("价格 \\$5 不是公式");
  assert.deepEqual(types(out), ["text"]);
  assert.equal(out[0].text, "价格 \\$5 不是公式");
});

test("parseMathSegments fenced 代码块内不解析", () => {
  const source = "```\n$a+b$\n$$c$$\n```";
  const out = parseMathSegments(source);
  assert.deepEqual(types(out), ["text"]);
  assert.equal(out[0].text, source);
});

test("parseMathSegments 多段顺序与文本保真", () => {
  const out = parseMathSegments("a $x$ b $$y$$ c \\(z\\) d");
  assert.deepEqual(types(out), [
    "text",
    "inline",
    "text",
    "block",
    "text",
    "inline",
    "text",
  ]);
  const rebuilt = out.map((seg) => (seg.type === "text" ? seg.text : seg.raw)).join("");
  assert.equal(rebuilt, "a $x$ b $$y$$ c \\(z\\) d");
});

test("R16_VENDORED_MATH_ENABLED 默认开启", () => {
  assert.equal(R16_VENDORED_MATH_ENABLED, true);
});