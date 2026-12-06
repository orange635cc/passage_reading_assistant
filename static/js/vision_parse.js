// r16 5.1/5.5 视觉解析：外发限额纯函数 + 开关。图像仅内存，不落盘、不入日志。
import { get, post } from "./api.js";

export const R16_VISION_PARSE_ENABLED = true;
export const MAX_VISION_PAGES = 2;
export const MAX_PAGE_BYTES = 1.5 * 1024 * 1024;
export const MAX_VISION_BODY_BYTES = 3 * 1024 * 1024;

const VISION_TIMEOUT_MS = 30000;
const VISION_TIMEOUT_REASON = "vision_timeout";

function base64Bytes(data) {
  const value = String(data == null ? "" : data);
  const clean = value.replace(/=+$/, "");
  return Math.floor((clean.length * 3) / 4);
}

// 按 base64 长度估算解码字节，逐页/总页数/请求体三重校验。
export function checkVisionLimits(images) {
  const list = Array.isArray(images) ? images : [];
  let pageBytes = 0;
  let bodyBytes = 0;
  if (list.length > MAX_VISION_PAGES) {
    return { ok: false, code: "too_many_pages", pageBytes, bodyBytes };
  }
  for (const image of list) {
    const data = String((image && image.data) || "");
    const bytes = base64Bytes(data);
    const mime = String((image && image.mime) || "");
    // 请求体按实际 base64 字符数（≈解码字节 ×4/3）+ JSON/字段开销累计。
    bodyBytes += data.length + 128 + mime.length;
    if (bytes > pageBytes) pageBytes = bytes;
    if (bytes > MAX_PAGE_BYTES) {
      return { ok: false, code: "page_too_large", pageBytes, bodyBytes };
    }
  }
  if (bodyBytes > MAX_VISION_BODY_BYTES) {
    return { ok: false, code: "body_too_large", pageBytes, bodyBytes };
  }
  return { ok: true, code: "ok", pageBytes, bodyBytes };
}
// 前端可用性：离线/未配置/未测通时禁用入口并给出具体原因（后端仍复核）。
export async function canUseVision() {
  if (!R16_VISION_PARSE_ENABLED) return { ok: false, reason: "视觉解析已停用" };
  let settings;
  let model;
  try {
    [settings, model] = await Promise.all([
      get("/api/v1/settings", { timeout: 4000 }),
      get("/api/v1/settings/model", { timeout: 4000 }),
    ]);
  } catch (error) {
    return { ok: false, reason: "无法读取模型设置" };
  }
  if (settings && settings.offline) {
    return { ok: false, reason: "离线模式：视觉解析不可用" };
  }
  const merged = Object.assign({}, (settings && settings.model) || {}, model || {});
  if (!merged.configured) return { ok: false, reason: "未配置模型：视觉解析不可用" };
  const last = merged.last_test || {};
  if (!last.ok) return { ok: false, reason: "模型未测通：视觉解析不可用" };
  if (!merged.enabled) return { ok: false, reason: "模型未启用：视觉解析不可用" };
  return { ok: true, reason: "" };
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const value = String(reader.result || "");
      resolve(value.slice(value.indexOf(",") + 1));
    };
    reader.onerror = () => reject(reader.error || new Error("读取图像失败"));
    reader.readAsDataURL(blob);
  });
}

// 成像：scale 2.0 起，超限降 1.5 / 1.0；base64 仅内存持有。
async function captureImages(pageObj, pageNo) {
  for (const scale of [2.0, 1.5, 1.0]) {
    const viewport = pageObj.getViewport({ scale });
    const canvas = document.createElement("canvas");
    canvas.width = Math.floor(viewport.width);
    canvas.height = Math.floor(viewport.height);
    const context = canvas.getContext("2d");
    await pageObj.render({ canvasContext: context, viewport }).promise;
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.82));
    if (!blob) continue;
    const data = await blobToBase64(blob);
    const images = [{ page: pageNo, mime: "image/jpeg", data }];
    if (checkVisionLimits(images).ok) return images;
  }
  return null;
}

// 显式单页视觉解析：不随翻页/选区/公式渲染自动触发；取消后丢弃响应并释放 base64。
export async function run(ctx, pageNo) {
  const context = ctx || {};
  if (!R16_VISION_PARSE_ENABLED) {
    return { status: "disabled", degraded_reason: "vision_disabled", page: pageNo };
  }
  const availability = await canUseVision();
  if (!availability.ok) {
    return {
      status: "degraded",
      degraded_reason: "vision_unavailable",
      message: availability.reason,
      page: pageNo,
    };
  }
  const pageObj = context.handle && context.handle.page;
  if (!pageObj || typeof pageObj.render !== "function") {
    return { status: "failed", degraded_reason: "vision_no_page", page: pageNo };
  }
  let images = null;
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), VISION_TIMEOUT_MS);
  const onAbort = () => controller.abort();
  if (context.signal) context.signal.addEventListener("abort", onAbort, { once: true });
  try {
    images = await captureImages(pageObj, pageNo);
    if (!images) {
      return { status: "degraded", degraded_reason: "vision_too_large", page: pageNo };
    }
    const payload = {
      purpose: "visual",
      paper_ids: context.paperId ? [context.paperId] : [],
      images,
      vision: { paper_id: context.paperId, page: pageNo, lang: context.lang || "en" },
    };
    const data = await post(
      "/api/v1/batches/" + encodeURIComponent(context.batchId) + "/qa",
      payload,
      { signal: controller.signal, timeout: VISION_TIMEOUT_MS + 5000 }
    );
    return (
      (data && data.vision) || {
        status: "failed",
        degraded_reason: "vision_empty",
        page: pageNo,
      }
    );
  } catch (error) {
    if (controller.signal.aborted) {
      return { status: "cancelled", degraded_reason: "vision_cancelled", page: pageNo };
    }
    return { status: "failed", degraded_reason: "vision_request_failed", page: pageNo };
  } finally {
    window.clearTimeout(timer);
    if (context.signal) context.signal.removeEventListener("abort", onAbort);
    if (images) {
      images.forEach((image) => {
        image.data = "";
      });
    }
  }
}