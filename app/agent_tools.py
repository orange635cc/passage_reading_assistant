"""Agent 工具注册表（r9 组③）：具名工具、进程内调用、零网络。

本轮工具为普通进程内函数调用（不做远程 MCP，AR-26）：
- ToolSpec 登记项含名称/描述/输入输出结构/错误码集合/handler；
- dispatch_tool 查表调用并产出 tool_calls 留痕结构
  （tool / input_summary ≤200 字不含正文 / result_count /
  elapsed_ms / error）；
- 未注册工具名 → E_FIELD_INVALID 拒绝，不静默执行。

依赖方向：本模块属 app 层，可调用 app 内既有服务（repo/
meta_service）；禁止 import socket/urllib（零网络静态断言口径）。
"""

import time
from dataclasses import dataclass
from typing import Callable, Optional

from infra.errors import AppError

from . import meta_service, repo

INPUT_SUMMARY_LIMIT = 200

_ALLOWED_FILTER_KEYS = ("q", "author", "year", "venue", "status")
_STATUS_VALUES = ("readable", "failed", "unsupported", "interrupted")


@dataclass
class ToolSpec:
    """Agent 工具登记项（结构可校验、集中定义）。"""

    name: str
    description: str
    input_schema: dict
    output_schema: dict
    error_codes: tuple
    handler: Callable


_REGISTRY = {}


def register_tool(spec):
    if not isinstance(spec, ToolSpec):
        raise AppError("E_FIELD_INVALID", detail="工具登记项结构非法")
    if not spec.name or spec.name in _REGISTRY:
        raise AppError("E_FIELD_INVALID", detail="工具名缺失或重复: " + str(spec.name))
    _REGISTRY[spec.name] = spec
    return spec


def list_tools():
    """工具注册表清单（GET /api/v1/agent 元信息用）。"""
    return [
        {
            "name": spec.name,
            "description": spec.description,
            "input_schema": spec.input_schema,
            "output_schema": spec.output_schema,
            "error_codes": list(spec.error_codes),
        }
        for spec in _REGISTRY.values()
    ]


def _summarize(params):
    parts = []
    for key, value in sorted((params or {}).items()):
        text = str(value)
        parts.append("{}={}".format(key, text[:60]))
    summary = "; ".join(parts)
    return summary[:INPUT_SUMMARY_LIMIT]


def dispatch_tool(name, batch_id, params=None):
    """查表调用工具并产出留痕结构（未注册名拒绝，不静默执行）。

    返回 (result, tool_call)；工具抛 AppError 时 tool_call.error
    记录错误码并由调用方决定终态（AR-27 场景 5），不静默吞错。
    """
    if params is not None and not isinstance(params, dict):
        raise AppError("E_FIELD_INVALID", detail="工具参数必须为对象")
    spec = _REGISTRY.get(name)
    if spec is None:
        raise AppError("E_FIELD_INVALID", detail="未注册工具: " + str(name))
    started = time.perf_counter()
    tool_call = {
        "tool": name,
        "input_summary": _summarize({"batch_id": batch_id, **(params or {})}),
        "result_count": 0,
        "elapsed_ms": 0,
        "error": None,
    }
    try:
        result = spec.handler(batch_id, params or {})
    except AppError as exc:
        elapsed = int((time.perf_counter() - started) * 1000)
        tool_call["elapsed_ms"] = elapsed
        tool_call["error"] = exc.code
        exc.tool_call = tool_call
        raise
    elapsed = int((time.perf_counter() - started) * 1000)
    tool_call["elapsed_ms"] = elapsed
    if isinstance(result, dict) and isinstance(result.get("items"), list):
        tool_call["result_count"] = len(result["items"])
    return result, tool_call


def _metadata_query_handler(batch_id, params):
    """metadata_query 工具：复用既有元数据查询（输出与直连一致）。

    输入：batch_id + q/author/year/venue/status 可选 AND 组合；
    输出与既有 GET /api/v1/batches/{bid}/metadata 完全一致
    （Agent 路由下底层行为与直连一致红线，AR-24）。
    """
    batch = repo.load_batch(batch_id)
    selected = params.get("paper_ids")
    if selected is not None:
        if not isinstance(selected, list) or any(not isinstance(pid, str) for pid in selected):
            raise AppError("E_FIELD_INVALID", detail="paper_ids 必须为论文编号数组")
        available = {paper["paper_id"] for paper in batch.get("papers", [])}
        if not set(selected).issubset(available):
            raise AppError("E_NOT_FOUND", detail="所选论文不存在")
        batch = dict(batch, papers=[paper for paper in batch.get("papers", []) if paper["paper_id"] in selected])
    filters = {}
    for key in _ALLOWED_FILTER_KEYS:
        value = params.get(key)
        if value in (None, "", []):
            continue
        if key == "year":
            year_text = str(value).strip()
            if year_text and not year_text.isdigit():
                raise AppError("E_FIELD_INVALID", detail="年份必须为四位数字")
            filters["year"] = year_text
        elif key == "status":
            if value not in _STATUS_VALUES:
                raise AppError(
                    "E_FIELD_INVALID", detail="status 取值非法: " + str(value)
                )
            filters["status"] = value
        else:
            filters[key] = str(value).strip()
    limit = params.get("limit") if params.get("limit") is not None else 50
    offset = params.get("offset") if params.get("offset") is not None else 0
    try:
        limit = int(limit)
        offset = int(offset)
    except (TypeError, ValueError):
        raise AppError("E_FIELD_INVALID", detail="limit/offset 必须为整数")
    if not (1 <= limit <= 200) or offset < 0:
        raise AppError("E_FIELD_INVALID", detail="limit/offset 超出范围")
    return meta_service.query_metadata(batch, filters, limit=limit, offset=offset)


register_tool(
    ToolSpec(
        name="metadata_query",
        description="按 q/author/year/venue/status 组合（AND 语义）查询批次内论文元数据",
        input_schema={
            "type": "object",
            "fields": {
                "q": "string，标题关键词（可选）",
                "author": "string，作者包含匹配（可选）",
                "year": "四位数字年份（可选）",
                "venue": "string，出版物包含匹配（可选）",
                "status": "readable/failed/unsupported/interrupted（可选）",
                "limit": "integer 1-200，默认 50",
                "offset": "integer ≥0，默认 0",
                "paper_ids": "论文编号数组（可选，限制查询范围）",
            },
        },
        output_schema={
            "type": "object",
            "fields": {
                "items": "论文元数据清单（paper_id/status/meta/sources/conflicts）",
                "total": "integer，命中总数",
                "limit": "integer",
                "offset": "integer",
            },
        },
        error_codes=("E_FIELD_INVALID", "E_NOT_FOUND"),
        handler=_metadata_query_handler,
    )
)
