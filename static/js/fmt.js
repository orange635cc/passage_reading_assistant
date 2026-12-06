const STATUS_LABELS = {
  pending: "待解析",
  parsing: "解析中",
  readable: "可提问",
  failed: "解析失败",
  unsupported: "不支持",
  interrupted: "已中断",
  creating: "创建中",
  partial: "部分就绪",
  ready: "已就绪",
  valid: "有效",
  invalidated: "已失效",
  superseded: "已被替换",
  completed: "已完成",
  running: "进行中",
};

const MODE_LABELS = {
  model_reading: "模型阅读",
  retrieval: "检索摘录模式",
  retrieval_classify: "检索归类模式",
  assist: "辅助理解模式",
  auto: "自动",
};

const LANG_LABELS = {
  zh: "中文",
  en: "英文",
  mixed: "中英混排",
  other: "其他",
  undetermined: "未判定",
};

const CAPABILITY_LABELS = {
  offline_limited: "离线有限",
  online_enhanced: "在线增强",
};

const HIT_MODE_LABELS = {
  same_lang: "同语言",
  lexicon: "术语桥接",
  paper_parallel: "论文内双语对照",
  online_enhance: "在线增强",
};

const TRANSLATION_STATUS_LABELS = {
  absent: "",
  skipped: "",
  pending: "待生成译文",
  ok: "已生成译文",
  failed: "未生成译文（翻译失败）",
  timeout: "未生成译文（超时）",
  quota_exceeded: "未生成译文（超出译文额度）",
  dropped: "未生成译文（已取消）",
  stale: "译文已过期",
};

const LANG_BADGES = {
  zh: "ZH",
  en: "EN",
  mixed: "MIXED",
  other: "OTHER",
  undetermined: "?",
};

const LANG_SHORT = {
  zh: "中",
  en: "英",
  mixed: "混排",
  other: "其他",
  undetermined: "未知",
};

const DEGRADED_LABELS = {
  offline: "离线模式：未生成译文（原文为准）",
  model_unavailable: "翻译模型不可用：未生成译文（原文为准）",
  disabled_by_user: "双语输出已关闭",
};

export function fmtTime(value) {
  if (!value) return "—";
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  const pad = (num) => String(num).padStart(2, "0");
  return (
    date.getFullYear() +
    "-" +
    pad(date.getMonth() + 1) +
    "-" +
    pad(date.getDate()) +
    " " +
    pad(date.getHours()) +
    ":" +
    pad(date.getMinutes()) +
    ":" +
    pad(date.getSeconds())
  );
}

export function fmtBytes(value) {
  const bytes = Number(value || 0);
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let size = bytes;
  let index = 0;
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024;
    index += 1;
  }
  return size.toFixed(1) + " " + units[index];
}

export function fmtRatio(value) {
  const ratio = Number(value || 0);
  if (!Number.isFinite(ratio)) return "0.0%";
  return (ratio * 100).toFixed(1) + "%";
}

export function fmtMode(value) {
  return MODE_LABELS[value] || value || "未知模式";
}

export function fmtLang(value) {
  return LANG_LABELS[value] || value || "未判定";
}

export function fmtCapability(value) {
  return CAPABILITY_LABELS[value] || value || "未知能力";
}

export function fmtHitMode(value) {
  return HIT_MODE_LABELS[value] || value || "";
}

export function fmtStatus(value) {
  return STATUS_LABELS[value] || value || "未知状态";
}

export function displayOrUnknown(value) {
  if (value === null || value === undefined) return "未识别";
  if (Array.isArray(value)) {
    return value.length ? value.join("、") : "未识别";
  }
  const textValue = String(value).trim();
  if (!textValue || textValue === "未识别") return "未识别";
  return textValue;
}

export function statusClass(value) {
  const known = [
    "pending",
    "parsing",
    "readable",
    "failed",
    "unsupported",
    "interrupted",
    "invalidated",
  ];
  return known.includes(value) ? "badge badge-" + value : "badge";
}

export function fmtSeconds(ms) {
  const value = Number(ms || 0);
  if (value <= 0) return "—";
  return (value / 1000).toFixed(1) + " 秒";
}
export function fmtTranslationStatus(value) {
  if (!value) return "";
  return Object.prototype.hasOwnProperty.call(TRANSLATION_STATUS_LABELS, value)
    ? TRANSLATION_STATUS_LABELS[value]
    : String(value);
}

export function fmtLangBadge(value) {
  return LANG_BADGES[value] || "?";
}

export function fmtLangDirection(src, dst) {
  return (LANG_SHORT[src] || "原文") + " → " + (LANG_SHORT[dst] || "中文");
}

export function fmtDegradedReason(value) {
  if (!value) return "";
  return DEGRADED_LABELS[value] || String(value);
}
