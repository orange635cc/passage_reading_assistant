"""Agent 调用链（trace）存储（r9 组④）：原子写、脱敏、检索、补全。

- TraceRecord 对齐 spec 7.1 字段最低集，缺字段或枚举越界构造失败；
- 原子写复用 infra.store.atomic.atomic_write_bytes（临时文件 +
  fsync + replace + .bak 回退），写失败仅告警不阻断主结果；
- 脱敏三防线：REDACT_KEYS 键名替换（复用 infra.logger.redact）、
  自由文本 200 字截断（复用 core.anchor.normalize_quote 口径）、
  设计层面不写论文正文（大量正文以 paper/page/para 标识回查）；
- environment=test 记录物理隔离至 traces/test/ 子目录并字段标注；
- 五键检索（trace_id/status/skill/batch_id/environment）+ 分页，
  懒补全（running + 关联任务已终态 → 先补全再返回，补全函数由
  编排层注入以保持本模块不依赖 app.tasks）。
"""

import json
import os

from infra import logger
from infra.store import paths
from infra.store.atomic import atomic_write_bytes

FORMAT_VERSION = 1
SNIPPET_LIMIT = 200

_STATUS_VALUES = (
    "running",
    "success",
    "degraded",
    "failed",
    "clarification_needed",
    "rejected",
)

_TERMINATION_VALUES = (
    "completed",
    "no_evidence",
    "paper_not_selected",
    "paper_unreadable",
    "version_invalid",
    "model_unavailable_degraded",
    "tool_failure",
    "task_timeout",
    "out_of_scope_rejected",
    "ambiguous_request",
    "step_limit_exceeded",
)

_ENVIRONMENT_VALUES = ("production", "test")

_REQUIRED_FIELDS = (
    "trace_id",
    "occurred_at",
    "trigger_source",
    "intent",
    "batch_id",
    "paper_ids",
    "source_versions",
    "skill",
    "tool_calls",
    "mode",
    "steps",
    "citation_check",
    "result_id",
    "status",
    "termination_reason",
    "environment",
)

_REDACT_KEYS = {"authorization", "api_key", "token", "credential"}


def _check_enum(value, allowed, label):
    if value not in allowed:
        raise ValueError("trace 字段 %s 越界: %r" % (label, value))
    return value


def _redact_value(value):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if str(key).lower() in _REDACT_KEYS:
                out[key] = "***"
            else:
                out[key] = _redact_value(item)
        return out
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, str) and len(value) > SNIPPET_LIMIT:
        return value[:SNIPPET_LIMIT] + "…(截断，超长正文请以 paper/page/para 回查)"
    return value


class TraceRecord:
    """Agent 调用链记录（spec 7.1 字段最低集）。"""

    def __init__(self, **fields):
        missing = [name for name in _REQUIRED_FIELDS if name not in fields]
        if missing:
            raise ValueError("trace 缺少必填字段: " + ", ".join(missing))
        _check_enum(fields["status"], _STATUS_VALUES, "status")
        _check_enum(fields["environment"], _ENVIRONMENT_VALUES, "environment")
        reason = fields["termination_reason"]
        if fields["status"] == "running":
            if reason not in (None, ""):
                raise ValueError("running 状态不得携带终止原因")
        else:
            if not reason:
                raise ValueError("终态必须携带终止原因")
            _check_enum(reason, _TERMINATION_VALUES, "termination_reason")
        self.data = dict(fields)
        self.data.setdefault("format_version", FORMAT_VERSION)
        self.data.setdefault("task_id", None)
        self.data.setdefault("finished_at", None)

    @property
    def trace_id(self):
        return self.data["trace_id"]

    def to_dict(self):
        return _redact_value(self.data)


def _trace_path(trace_id_value, environment="production"):
    base = paths.traces_dir()
    if environment == "test":
        base = os.path.join(base, "test")
    return os.path.join(base, trace_id_value + ".json")


def write_trace(record):
    """原子写一条 trace（写失败仅告警，不阻断主结果）。

    返回 True/False 表示是否落盘成功（调用方可留痕，不抛异常）。
    """
    if not isinstance(record, TraceRecord):
        raise ValueError("write_trace 需要 TraceRecord")
    try:
        path = _trace_path(record.trace_id, record.data.get("environment", "production"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        payload = json.dumps(record.to_dict(), ensure_ascii=False, indent=2)
        atomic_write_bytes(path, payload.encode("utf-8"))
        return True
    except Exception as exc:  # noqa: BLE001
        logger.get_logger().warning(
            "trace_write_failed trace_id=%s error=%s", record.trace_id, exc
        )
        return False


def _load_file(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def load_trace(trace_id_value, environment=None):
    """按 trace_id 读取单条；不存在返回 None，损坏返回 {"corrupt": True}。"""
    from infra.store import paths as _paths

    _paths.check_trace_id(trace_id_value)
    candidates = [_trace_path(trace_id_value, environment or "production")]
    if environment is None:
        candidates.append(_trace_path(trace_id_value, "test"))
    for path in candidates:
        if not os.path.isfile(path):
            continue
        try:
            return _load_file(path)
        except (ValueError, OSError):
            return {"trace_id": trace_id_value, "corrupt": True}
    return None


def update_trace(trace_id_value, updates, environment=None):
    """终态补全：读-改-写（不产生新文件，trace_id 不变）。

    updates 仅接受补全白名单字段（finished_at/result_id/status/
    termination_reason/citation_check/mode/task_id/steps/tool_calls/
    result/skill/adaptations）；写失败仅告警返回 False。
    """
    from infra.store import paths as _paths

    _paths.check_trace_id(trace_id_value)
    allowed = {
        "finished_at",
        "result_id",
        "status",
        "termination_reason",
        "citation_check",
        "mode",
        "task_id",
        "steps",
        "tool_calls",
        "result",
        "skill",
        "adaptations",
        "result_ref",
    }
    data = load_trace(trace_id_value, environment)
    if data is None:
        logger.get_logger().warning("trace_update_missing trace_id=%s", trace_id_value)
        return False
    if data.get("corrupt"):
        logger.get_logger().warning("trace_update_corrupt trace_id=%s", trace_id_value)
        return False
    env = data.get("environment", "production")
    for key, value in updates.items():
        if key not in allowed:
            raise ValueError("补全字段不在白名单: " + str(key))
    data.update(updates)
    _check_enum(data.get("status"), _STATUS_VALUES, "status")
    _check_enum(
        data.get("termination_reason"), _TERMINATION_VALUES, "termination_reason"
    )
    path = _trace_path(trace_id_value, env)
    try:
        payload = json.dumps(_redact_value(data), ensure_ascii=False, indent=2)
        atomic_write_bytes(path, payload.encode("utf-8"))
        return True
    except Exception as exc:  # noqa: BLE001
        logger.get_logger().warning(
            "trace_update_failed trace_id=%s error=%s", trace_id_value, exc
        )
        return False


def list_traces(
    trace_id_value=None,
    status=None,
    skill_name=None,
    batch_id=None,
    environment=None,
    limit=50,
    offset=0,
    completer=None,
):
    """五键过滤检索（命中多条按 occurred_at 降序）。

    completer 为编排层注入的懒补全函数 completer(data) -> data|None：
    发现 status=running 的记录先补全再返回（本模块不依赖 app.tasks）。
    损坏文件跳过并计 skipped（读修复口径），不整体失败。
    """
    limit = max(1, min(int(limit or 50), 200))
    offset = max(0, int(offset or 0))
    base = paths.traces_dir()
    roots = [base] if environment in (None, "production") else []
    if environment in (None, "test"):
        roots.append(os.path.join(base, "test"))
    records = []
    skipped = 0
    for root in roots:
        if not os.path.isdir(root):
            continue
        for name in os.listdir(root):
            if not name.endswith(".json"):
                continue
            path = os.path.join(root, name)
            try:
                data = _load_file(path)
            except (ValueError, OSError):
                skipped += 1
                continue
            if trace_id_value and data.get("trace_id") != trace_id_value:
                continue
            if status and data.get("status") != status:
                continue
            if skill_name and (data.get("skill") or {}).get("name") != skill_name:
                continue
            if batch_id and data.get("batch_id") != batch_id:
                continue
            if environment and data.get("environment") != environment:
                continue
            if (
                data.get("status") == "running"
                and completer is not None
            ):
                try:
                    completed = completer(dict(data))
                except Exception:  # noqa: BLE001
                    completed = None
                if completed:
                    data = completed
            records.append(data)
    records.sort(
        key=lambda item: str(item.get("occurred_at") or ""), reverse=True
    )
    total = len(records)
    return {
        "items": records[offset : offset + limit],
        "total": total,
        "limit": limit,
        "offset": offset,
        "skipped_corrupt": skipped,
    }