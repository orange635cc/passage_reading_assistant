"""双语输出纯函数层：文本归一、哈希、语言判定、分段、解析与配额。

本包禁止读写文件、访问网络或读取配置。
"""

TARGET_LANG = "zh"
NORMALIZER_VERSION = 1

STATUS_ABSENT = "absent"
STATUS_SKIPPED = "skipped"
STATUS_PENDING = "pending"
STATUS_OK = "ok"
STATUS_FAILED = "failed"
STATUS_TIMEOUT = "timeout"
STATUS_QUOTA_EXCEEDED = "quota_exceeded"
STATUS_DROPPED = "dropped"
STATUS_STALE = "stale"

STATUS_LABELS = {
    STATUS_ABSENT: "未进入翻译",
    STATUS_SKIPPED: "无需翻译",
    STATUS_PENDING: "待生成译文",
    STATUS_OK: "已生成译文",
    STATUS_FAILED: "未生成译文（翻译失败）",
    STATUS_TIMEOUT: "未生成译文（超时）",
    STATUS_QUOTA_EXCEEDED: "未生成译文（超出译文额度）",
    STATUS_DROPPED: "未生成译文（已取消）",
    STATUS_STALE: "译文已过期",
}

LIMITS = {
    "item": 400,
    "answer": 1600,
    "citation": 1200,
    "card": 3000,
    "table": 6000,
    "task_chars": 9000,
    "task_calls": 3,
    "request_chars": 3000,
    "segment_chars": 1500,
}