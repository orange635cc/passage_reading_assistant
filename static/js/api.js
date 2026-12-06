import { pref } from "./store.js";

export const ERROR_TEXT = {
  E_FILE_TYPE: "文件格式不支持，仅接受 PDF 文件",
  E_FILE_SIZE: "文件超出容量或页数上限",
  E_NO_TEXT_LAYER: "文件不含文本层（可能是扫描件），无法检索",
  E_TEXT_UNREADABLE: "文本层不可读，编码无法还原",
  E_PARSE_FAILED: "文件解析失败，请确认文件未损坏后重试",
  E_PARSE_UNSUPPORTED: "文件包含加密或不支持的特性",
  E_PARSE_INTERRUPTED: "解析被中断，可重新上传继续解析",
  E_TIMEOUT: "任务处理超时，可稍后重试",
  E_OUT_OF_SCOPE: "未在已入库论文中找到依据",
  E_ANCHOR_INVALID: "引用定位校验未通过",
  E_BATCH_LIMIT: "数量超出允许范围",
  E_STORAGE_QUOTA: "数据目录容量不足，请清理后重试",
  E_DISK_FULL: "磁盘剩余空间不足",
  E_WRITE_FAILED: "写入失败，请检查文件是否被占用",
  E_DIR_NOT_WRITABLE: "数据目录不可写",
  E_READING_CONFIG: "请先在设置中启用并配置模型，才能阅读论文",
  E_READING_FAILED: "模型阅读未完成，请重试",
  E_MODEL_UNAVAILABLE: "模型暂时无法连接，请检查设置后重试",
  E_MODEL_UNAUTHORIZED: "模型授权失败，请检查 API 密钥",
  E_SERVICE_DOWN: "本地服务不可用",
  E_PORT_IN_USE: "端口已被占用",
  E_ENV_UNSUPPORTED: "运行环境不满足要求",
  E_HOST_NOT_LOOPBACK: "仅支持本机回环地址访问",
  E_ORIGIN_REJECTED: "跨源或异常主机请求被拒绝",
  E_PATH_FORBIDDEN: "路径越权访问被拒绝",
  E_PAPER_NOT_READY: "论文尚未就绪，暂不可用",
  E_BATCH_EMPTY: "批次为空，请先入库论文",
  E_NOT_FOUND: "资源不存在",
  E_CONFIRM_REQUIRED: "该操作需要二次确认",
  E_BACKUP_INCOMPATIBLE: "备份版本不兼容或校验失败",
  E_REQUEST_TOO_LARGE: "请求体超出上限",
  E_QA_INPUT: "提问内容或参数不合法",
  E_FIELD_INVALID: "字段格式不合法",
  E_OFFLINE_BLOCKED: "离线开关已开启，禁止外网请求",
  E_RECORD_TRUNCATED: "记录文件末行损坏已截断",
};

export class ApiError extends Error {
  constructor(code, message, detail, status) {
    super(message || ERROR_TEXT[code] || "请求失败");
    this.name = "ApiError";
    this.code = code || "E_SERVICE_DOWN";
    this.detail = detail === undefined ? null : detail;
    this.status = status || 0;
  }
}

export function describeError(error) {
  if (!error) return "未知错误";
  if (error instanceof ApiError) {
    const base = error.message || ERROR_TEXT[error.code] || "请求失败";
    return base + "（" + error.code + "）";
  }
  return error.message || String(error);
}

function headersFor(method, payload) {
  const headers = {};
  if (method !== "GET") {
    headers["X-Requested-With"] = "XMLHttpRequest";
  }
  if (payload !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  return headers;
}

async function request(method, path, payload, options) {
  const settings = Object.assign({ timeout: 30000 }, options);
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), settings.timeout);
  let response;
  try {
    response = await fetch(path, {
      method: method,
      headers: headersFor(method, payload),
      body: payload === undefined ? undefined : JSON.stringify(payload),
      cache: "no-store",
      signal: settings.signal || controller.signal,
    });
  } catch (error) {
    window.clearTimeout(timer);
    if (error && error.name === "AbortError") {
      throw new ApiError("E_TIMEOUT", "请求超时，请重试");
    }
    throw new ApiError("E_SERVICE_DOWN", ERROR_TEXT.E_SERVICE_DOWN);
  }
  window.clearTimeout(timer);
  let body = null;
  try {
    body = await response.json();
  } catch (error) {
    body = null;
  }
  if (!body) {
    throw new ApiError("E_SERVICE_DOWN", "响应格式异常", null, response.status);
  }
  if (body.ok === false) {
    const info = body.error || {};
    throw new ApiError(info.code, info.message, info.detail, response.status);
  }
  if (!response.ok) {
    throw new ApiError("E_WRITE_FAILED", "请求失败", null, response.status);
  }
  return body.data;
}

export const get = (path, options) => request("GET", path, undefined, options);
export const post = (path, payload, options) => request("POST", path, payload || {}, options);
export const put = (path, payload, options) => request("PUT", path, payload || {}, options);
export const patch = (path, payload, options) => request("PATCH", path, payload || {}, options);
export const del = (path, payload, options) => request("DELETE", path, payload || {}, options);

export function health() {
  return get("/api/v1/health", { timeout: 4000 });
}

export function uploadWithProgress(path, file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", path);
    xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
    xhr.setRequestHeader("Idempotency-Key", "up-" + Date.now() + "-" + file.size);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && typeof onProgress === "function") {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };
    xhr.onerror = () =>
      reject(new ApiError("E_SERVICE_DOWN", ERROR_TEXT.E_SERVICE_DOWN));
    xhr.onload = () => {
      let body = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch (error) {
        body = null;
      }
      if (!body) {
        reject(new ApiError("E_SERVICE_DOWN", "响应格式异常", null, xhr.status));
        return;
      }
      if (body.ok === false) {
        const info = body.error || {};
        reject(new ApiError(info.code, info.message, info.detail, xhr.status));
        return;
      }
      resolve(body.data);
    };
    const form = new FormData();
    form.append("file", file, file.name);
    xhr.send(form);
  });
}

export function pollTask(taskId, options) {
  const settings = Object.assign({ baseDelay: 1000, slowDelay: 3000, signal: null }, options);
  let stopped = false;
  let idleCount = 0;
  let lastProgress = "";

  const cancel = () => {
    stopped = true;
  };

  const promise = new Promise((resolve, reject) => {
    const tick = async () => {
      if (stopped) return;
      try {
        const task = await get("/api/v1/tasks/" + encodeURIComponent(taskId));
        if (settings.signal && settings.signal.aborted) {
          stopped = true;
          return;
        }
        if (typeof settings.onUpdate === "function") {
          settings.onUpdate(task);
        }
        if (task.status === "completed" || task.status === "failed") {
          resolve(task);
          return;
        }
        const snapshot = JSON.stringify(task.progress || {});
        if (snapshot === lastProgress) {
          idleCount += 1;
        } else {
          idleCount = 0;
          lastProgress = snapshot;
        }
        const delay = idleCount >= 5 ? settings.slowDelay : settings.baseDelay;
        window.setTimeout(tick, delay);
      } catch (error) {
        reject(error);
      }
    };
    window.setTimeout(tick, settings.baseDelay);
  });

  return { promise, cancel };
}

export function currentBatchId() {
  return pref.get("pr.currentBatch", null);
}
export function getTranslationSettings() {
  return get("/api/v1/settings/translation");
}

export function updateTranslationSettings(enabled, confirm) {
  return patch("/api/v1/settings/translation", {
    enabled: enabled === true,
    confirm: confirm === true,
  });
}

export function fillTranslations(batchId, items, taskId) {
  const payload = { batch_id: batchId, items: items || [] };
  if (taskId) payload.task_id = taskId;
  return post("/api/v1/translation/fill", payload, { timeout: 30000 });
}

export function purgeTranslations(batchId) {
  return del("/api/v1/batches/" + encodeURIComponent(batchId) + "/translations", {
    confirm: true,
  });
}
