"""请求处理器：安全校验、路由分发与接口绑定。"""

import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, unquote, urlparse

from app import (
    agent_service,
    batch_service,
    capability_service,
    card_service,
    compare_service,
    config_service,
    ingest_service,
    lexicon_service,
    meta_enrich_service,
    meta_service,
    qa_service,
    repo,
    source_service,
    tasks,
    trace_store,
    translate_service,
    vision_service,
    workspace_service,
)
from core import naming
from infra import clock, logger
from infra.errors import AppError
from infra.store import paths

from . import response, router, security, static_server

ROUTER = router.Router()
IDEMPOTENCY = tasks.IDEMPOTENCY


class Raw:
    def __init__(self, body, content_type, filename=None):
        self.body = body
        self.content_type = content_type
        self.filename = filename


def _q(query, key, default=None):
    values = query.get(key)
    if not values:
        return default
    return values[0]


def _qi(query, key, default=None):
    raw = _q(query, key)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise AppError("E_FIELD_INVALID", detail="参数 {} 需为整数".format(key))


class ApiHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "PassageReading/" + clock.VERSION
    sys_version = ""
    timeout = 30

    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        self._dispatch("GET")

    def do_HEAD(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_PATCH(self):
        self._dispatch("PATCH")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def _dispatch(self, method):
        started = time.perf_counter()
        request_id = uuid.uuid4().hex[:12]
        path = "/"
        interface = "-"
        try:
            port = self.server.server_port
            if not security.check_host(self.headers, port):
                raise AppError("E_ORIGIN_REJECTED", detail="Host 不在允许范围")
            parsed = urlparse(self.path)
            path = parsed.path or "/"
            if not path.startswith("/api/"):
                self._serve_static(method, unquote(path))
                return
            interface = method + " " + path
            if method in security.WRITE_METHODS and not security.check_origin(self.headers, port):
                raise AppError("E_ORIGIN_REJECTED", detail="Origin 校验未通过")
            route, params = ROUTER.match(method, path)
            interface = route.name
            query = parse_qs(parsed.query, keep_blank_values=True)
            payload = self._read_payload()
            key = security.read_idempotency_key(self.headers) if method in security.WRITE_METHODS else None
            if key:
                cached = IDEMPOTENCY.get(key)
                if cached:
                    data = cached["data"]
                    if isinstance(data, dict):
                        data = dict(data, replayed=True)
                    response.send_ok(
                        self,
                        data,
                        status=cached["status"],
                        request_id=request_id,
                        elapsed_ms=clock.elapsed_ms(started),
                    )
                    logger.request_logged(interface, "replayed", clock.elapsed_ms(started))
                    return
            func = getattr(self, "api_" + route.handler)
            result = func(params, payload, query)
            if isinstance(result, Raw):
                response.send_bytes(
                    self,
                    result.body,
                    result.content_type,
                    filename=result.filename,
                    extra={"X-Request-Id": request_id},
                )
                logger.request_logged(interface, "200", clock.elapsed_ms(started))
                return
            status, data = result if isinstance(result, tuple) else (200, result)
            if key:
                IDEMPOTENCY.put(key, {"data": data, "status": status})
            response.send_ok(
                self,
                data,
                status=status,
                request_id=request_id,
                elapsed_ms=clock.elapsed_ms(started),
            )
            logger.request_logged(interface, str(status), clock.elapsed_ms(started))
        except AppError as exc:
            if exc.code == "E_REQUEST_TOO_LARGE":
                self.close_connection = True
            response.send_error(
                self,
                exc,
                request_id=request_id,
                elapsed_ms=clock.elapsed_ms(started),
            )
            logger.request_logged(interface, exc.code, clock.elapsed_ms(started))
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as exc:  # noqa: BLE001
            logger.log_exception()
            error = AppError("E_SERVICE_DOWN", message="请求处理发生内部异常，请查看服务日志", detail=str(exc), retryable=True, http_status=500)
            response.send_error(
                self,
                error,
                request_id=request_id,
                elapsed_ms=clock.elapsed_ms(started),
            )
            logger.request_logged(interface, error.code, clock.elapsed_ms(started))

    def _serve_static(self, method, path):
        if method != "GET":
            raise AppError("E_NOT_FOUND", detail="静态资源仅支持 GET")
        result = static_server.serve(path, dict(self.headers.items()))
        if result["status"] == 304:
            response.send_not_modified(self, result["headers"]["ETag"])
            return
        response.send_bytes(
            self,
            result["body"],
            result["headers"]["Content-Type"],
            cache=response.STATIC_CACHE,
            extra={"ETag": result["headers"]["ETag"]},
        )

    def _read_payload(self):
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" in content_type.lower():
            raw = security.read_body(self, security.MAX_UPLOAD_BYTES)
            return security.parse_multipart(content_type, raw)
        raw = security.read_body(self, security.MAX_JSON_BYTES)
        if not raw:
            return {}
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise AppError("E_FIELD_INVALID", detail="请求体不是合法 JSON")
        if not isinstance(payload, dict):
            raise AppError("E_FIELD_INVALID", detail="请求体必须是 JSON 对象")
        return payload

    @staticmethod
    def _confirm(payload, query):
        value = payload.get("confirm") if isinstance(payload, dict) else None
        if value is True:
            return True
        return _q(query, "confirm") in ("true", "1")

    def _settings(self):
        return config_service.get_settings()

    def api_health(self, params, body, query):
        settings = self._settings()
        snapshot = workspace_service.storage_snapshot()
        batches = repo.list_batches()
        papers = sum(len(batch.get("papers", [])) for batch in batches)
        cards = sum(len(repo.list_cards(batch["batch_id"])) for batch in batches)
        tables = sum(len(repo.list_tables(batch["batch_id"])) for batch in batches)
        host, port = self.server.server_address[:2]
        return {
            "version": clock.VERSION,
            "static_version": getattr(self.server, "static_version", "00000000"),
            "started_at": getattr(self.server, "started_at", ""),
            "listen": "{}:{}".format(host, port),
            "data_dir": paths.data_dir(),
            "mode": settings["mode"],
            "offline": settings["offline"],
            "scale": {
                "batches": len(batches),
                "papers": papers,
                "cards": cards,
                "tables": tables,
            },
            "storage": {
                key: snapshot[key]
                for key in ("used_bytes", "limit_bytes", "ratio", "level")
            },
        }

    def api_capabilities(self, params, body, query):
        return capability_service.capabilities()

    def api_batches_list(self, params, body, query):
        items = batch_service.list_batches()
        return {"items": items, "count": len(items)}

    def api_batches_create(self, params, body, query):
        data = batch_service.create_batch(body.get("topic"))
        repo.append_record(
            data["batch_id"],
            {
                "type": "batch",
                "record_id": naming.record_id(),
                "action": "created",
                "occurred_at": clock.now_iso(),
            },
        )
        return data

    def api_batch_detail(self, params, body, query):
        batch = repo.load_batch(params["bid"])
        papers = []
        for paper in batch.get("papers", []):
            progress = repo.load_progress(batch["batch_id"], paper["paper_id"])
            entry = dict(paper)
            entry["progress"] = {
                "page_done": int(progress.get("page_done", 0)),
                "total_pages": int(progress.get("total_pages") or paper.get("page_count") or 0),
                "elapsed_ms": int(progress.get("elapsed_ms", 0)),
                "stage": progress.get("stage") or paper.get("status"),
            }
            papers.append(entry)
        result = dict(batch)
        result["papers"] = papers
        result["paper_count"] = len(papers)
        return result

    def api_batch_delete(self, params, body, query):
        return batch_service.delete_batch(params["bid"], confirm=self._confirm(body, query))

    def api_paper_upload(self, params, body, query):
        bid = params["bid"]
        repo.load_batch(bid)
        part = body.get("file") if isinstance(body, dict) else None
        if not part or not part.get("data"):
            raise AppError("E_FILE_TYPE", detail="缺少 file 字段")
        result = ingest_service.ingest_async(
            bid, part["data"], part.get("filename") or "paper.pdf"
        )
        return (202 if result.get("task_id") else 200), result

    def api_paper_detail(self, params, body, query):
        bid, pid = params["bid"], params["pid"]
        try:
            detail = repo.load_paper(bid, pid)
        except AppError:
            batch = repo.load_batch(bid)
            paper = batch_service.find_paper(batch, pid)
            if paper is None:
                raise AppError("E_NOT_FOUND", detail="论文不存在")
            detail = dict(paper)
        progress = repo.load_progress(bid, pid)
        detail["progress"] = {
            "page_done": int(progress.get("page_done", 0)),
            "total_pages": int(progress.get("total_pages") or detail.get("page_count") or 0),
            "elapsed_ms": int(progress.get("elapsed_ms", 0)),
            "stage": progress.get("stage") or detail.get("status"),
        }
        detail.setdefault("pages", detail.get("page_count", 0))
        return detail

    def api_paper_source(self, params, body, query):
        data = source_service.read_source(params["bid"], params["pid"])
        return Raw(data, "application/pdf", filename=params["pid"] + ".pdf")

    def api_paper_remove(self, params, body, query):
        return ingest_service.remove_paper(
            params["bid"], params["pid"], confirm=self._confirm(body, query)
        )

    def api_paper_reparse(self, params, body, query):
        bid, pid = params["bid"], params["pid"]
        batch = repo.load_batch(bid)
        if batch_service.find_paper(batch, pid) is None:
            raise AppError("E_NOT_FOUND", detail="论文不存在")
        part = body.get("file") if isinstance(body, dict) else None
        data = part.get("data") if part else None
        filename = part.get("filename") if part else None
        if data is None:
            raise AppError("E_FILE_TYPE", detail=ingest_service.REPARSE_NO_FILE_DETAIL)
        task = tasks.create_task("reparse", pid)

        def job():
            try:
                tasks.update_progress(task["task_id"], {"stage": "parsing"})
                detail = ingest_service.reparse(bid, pid, data=data, filename=filename)
                tasks.set_result(
                    task["task_id"],
                    "completed",
                    result={"paper_id": pid, "version": detail.get("version")},
                )
            except AppError as exc:
                tasks.set_result(task["task_id"], "failed", exc.to_payload())
            except Exception as exc:  # noqa: BLE001
                tasks.set_result(
                    task["task_id"],
                    "failed",
                    AppError("E_PARSE_FAILED", detail=str(exc)).to_payload(),
                )

        threading.Thread(target=job, name="reparse-" + pid, daemon=True).start()
        return 202, {"task_id": task["task_id"], "status": "pending"}

    def api_task_detail(self, params, body, query):
        record = tasks.get_task(params["tid"])
        if record is None:
            raise AppError("E_NOT_FOUND", detail="任务不存在")
        return record

    def api_tasks_list(self, params, body, query):
        items = tasks.list_tasks()
        items.sort(key=lambda item: item.get("created_at", ""), reverse=True)
        return {"items": items, "count": len(items)}

    def api_qa(self, params, body, query):
        batch = repo.load_batch(params["bid"])
        purpose = body.get("purpose")
        if purpose not in (None, "qa", "visual"):
            raise AppError("E_FIELD_INVALID", detail={"sub": "purpose"})
        images = body.get("images")
        vision = body.get("vision")
        if purpose == "visual":
            vision_service.validate_images(images)
            if not isinstance(vision, dict):
                raise AppError("E_FIELD_INVALID", detail={"sub": "vision"})
            paper_id = vision.get("paper_id")
            if paper_id is not None:
                paths.check_paper_id(paper_id)
            page = vision.get("page")
            if page is not None and (
                not isinstance(page, int) or isinstance(page, bool) or page < 1
            ):
                raise AppError("E_FIELD_INVALID", detail={"sub": "vision"})
            lang = vision.get("lang")
            if lang is not None and (not isinstance(lang, str) or not lang or len(lang) > 16):
                raise AppError("E_FIELD_INVALID", detail={"sub": "vision"})
        return qa_service.ask(
            batch,
            body.get("question"),
            paper_ids=body.get("paper_ids"),
            session_id=body.get("session_id"),
            mode=body.get("mode") or "model",
            max_quotes=body.get("max_quotes"),
            purpose=purpose,
            images=images,
            vision=vision,
        )

    def api_qa_records(self, params, body, query):
        limit = _qi(query, "limit", 200)
        items = qa_service.list_qa_records(params["bid"], limit=limit)
        return {"items": items, "count": len(items)}

    def api_card_create(self, params, body, query):
        batch = repo.load_batch(params["bid"])
        force = bool(body.get("force_regenerate"))
        task_id = card_service.generate_async(batch, params["pid"], force, model_reading=True)
        return 202, {"task_id": task_id, "status": "pending"}

    def api_card_get(self, params, body, query):
        return card_service.get_card(params["bid"], params["pid"])

    def api_card_export(self, params, body, query):
        text = card_service.export_card(params["bid"], params["pid"])
        filename = "card-{}.md".format(params["pid"])
        return Raw(text.encode("utf-8"), "text/markdown; charset=utf-8", filename)

    def api_comparison_create(self, params, body, query):
        batch = repo.load_batch(params["bid"])
        paper_ids = body.get("paper_ids")
        if not isinstance(paper_ids, list):
            raise AppError("E_BATCH_LIMIT", detail="paper_ids 需为数组")
        task_id = compare_service.generate_async(batch, paper_ids, model_reading=True)
        return 202, {"task_id": task_id, "status": "pending"}

    def api_comparison_get(self, params, body, query):
        table = compare_service.get_table(params["bid"], params["tid"])
        if table.get("status") != "valid":
            raise AppError(
                "E_PAPER_NOT_READY",
                detail=table.get("invalidated_reason") or "对比表已失效",
            )
        return table

    def api_comparison_export(self, params, body, query):
        text = compare_service.export_table(params["bid"], params["tid"])
        filename = "comparison-{}.md".format(params["tid"])
        return Raw(text.encode("utf-8"), "text/markdown; charset=utf-8", filename)

    def api_metadata_list(self, params, body, query):
        batch = repo.load_batch(params["bid"])
        meta_enrich_service.ensure_batch_enriched(batch)
        filters = {
            "q": _q(query, "q"),
            "author": _q(query, "author"),
            "year": _q(query, "year"),
            "venue": _q(query, "venue"),
            "status": _q(query, "status"),
        }
        result = meta_service.query_metadata(
            batch,
            filters,
            limit=_qi(query, "limit", 50),
            offset=_qi(query, "offset", 0),
        )
        for item in result.get("items", []):
            meta = item.get("meta") or {}
            if "ai_attempted" in meta:
                item["ai_attempted"] = meta.get("ai_attempted")
            if "enrich_status" in meta:
                item["enrich_status"] = meta.get("enrich_status")
        return result

    def api_metadata_patch(self, params, body, query):
        batch = repo.load_batch(params["bid"])
        detail = meta_service.update_metadata(batch, params["pid"], body.get("fields"))
        return detail

    def api_passage(self, params, body, query):
        bid = _q(query, "batch")
        if not bid:
            raise AppError("E_FIELD_INVALID", detail="缺少 batch 参数")
        batch = repo.load_batch(bid)
        paper_id = _q(query, "paper")
        if not paper_id:
            raise AppError("E_FIELD_INVALID", detail="缺少 paper 参数")
        page = _qi(query, "page")
        para = _qi(query, "para", 1)
        if page is None:
            raise AppError("E_FIELD_INVALID", detail="缺少 page 参数")
        return qa_service.get_passage(batch, paper_id, page, para)

    def api_storage(self, params, body, query):
        return workspace_service.storage_snapshot()

    def api_records_delete(self, params, body, query):
        confirm = self._confirm(body, query)
        return workspace_service.delete_records(
            batch_id=body.get("batch_id"),
            record_type=body.get("record_type"),
            since=body.get("since"),
            until=body.get("until"),
            confirm=confirm,
        )

    def api_backup_export(self, params, body, query):
        return 202, workspace_service.export_backup(body.get("target_path"))

    def api_backup_import(self, params, body, query):
        confirm = body.get("confirm") is True
        return 202, workspace_service.import_backup(
            body.get("source_path"),
            strategy=body.get("strategy") or "merge",
            confirm=confirm,
        )

    def api_settings_get(self, params, body, query):
        return config_service.get_settings()

    def api_settings_patch(self, params, body, query):
        return config_service.update_settings(
            offline=body.get("offline"),
            confirm=body.get("confirm") is True,
            translation_enabled=body.get("translation_enabled"),
        )

    def api_translation_settings_get(self, params, body, query):
        return translate_service.settings_view()

    def api_translation_settings_patch(self, params, body, query):
        return translate_service.set_enabled(
            body.get("enabled"), confirm=body.get("confirm") is True
        )

    def api_translation_fill(self, params, body, query):
        batch_id = body.get("batch_id")
        if not batch_id:
            raise AppError("E_FIELD_INVALID", detail="缺少 batch_id")
        batch = repo.load_batch(batch_id)
        return translate_service.fill(
            batch,
            None,
            body.get("items"),
            task_id=body.get("task_id"),
        )

    def api_translation_purge(self, params, body, query):
        return translate_service.purge_batch_cache(
            params["bid"], confirm=self._confirm(body, query)
        )

    def api_model_get(self, params, body, query):
        return config_service.get_model_config()

    def api_model_put(self, params, body, query):
        return config_service.save_model_config(
            body.get("address"),
            credential=body.get("credential"),
            model_name=body.get("model"),
        )

    def api_model_delete(self, params, body, query):
        return config_service.delete_model_config()

    def api_model_test(self, params, body, query):
        return config_service.test_model()

    def api_lexicon_list(self, params, body, query):
        keyword = _q(query, "q")
        if keyword and len(keyword) > 40:
            raise AppError("E_FIELD_INVALID", detail="关键词不超过 40 字")
        return lexicon_service.list_entries(
            source=_q(query, "source"),
            q=keyword,
            limit=_qi(query, "limit", 50),
            offset=_qi(query, "offset", 0),
        )

    def api_lexicon_create(self, params, body, query):
        return lexicon_service.create_entry(
            body.get("zh"), body.get("en"), note=body.get("note")
        )

    def api_lexicon_patch(self, params, body, query):
        return lexicon_service.update_entry(
            params["eid"],
            zh=body.get("zh"),
            en=body.get("en"),
            note=body.get("note"),
        )

    def api_lexicon_delete(self, params, body, query):
        return lexicon_service.delete_entry(
            params["eid"], confirm=self._confirm(body, query)
        )

    def api_diagnostics(self, params, body, query):
        return config_service.build_diagnostics()

    def api_agent(self, params, body, query):
        """Agent 统一编排入口（r9：五路路由 + trace 留痕）。"""
        batch_id = body.get("batch_id")
        if not isinstance(batch_id, str) or not batch_id:
            raise AppError("E_FIELD_INVALID", detail="batch_id 必填")
        text = body.get("text") or ""
        if not isinstance(text, str) or len(text) > 500:
            raise AppError("E_QA_INPUT", detail="text 需为 1-500 字")
        action = body.get("action")
        if action not in (
            None,
            "speed_read",
            "compare",
            "comparison",
            "metadata_query",
            "ask",
        ):
            raise AppError("E_FIELD_INVALID", detail="action 取值非法")
        paper_ids = body.get("paper_ids")
        if paper_ids is not None and not isinstance(paper_ids, list):
            raise AppError("E_FIELD_INVALID", detail="paper_ids 需为数组")
        if paper_ids is not None:
            for pid in paper_ids:
                paths.check_paper_id(pid)
        quotes = body.get("quotes")
        normalized_quotes = None
        if quotes is not None:
            if not isinstance(quotes, list) or len(quotes) > 3:
                raise AppError("E_FIELD_INVALID", detail={"sub": "quotes"})
            normalized_quotes = []
            for item in quotes:
                if not isinstance(item, dict):
                    raise AppError("E_FIELD_INVALID", detail={"sub": "quotes"})
                paper_id = item.get("paper_id")
                paths.check_paper_id(paper_id)
                page = item.get("page")
                if not isinstance(page, int) or isinstance(page, bool) or page < 1:
                    raise AppError("E_FIELD_INVALID", detail={"sub": "quotes"})
                para = item.get("para")
                if para is not None and (
                    not isinstance(para, int) or isinstance(para, bool) or para < 1
                ):
                    raise AppError("E_FIELD_INVALID", detail={"sub": "quotes"})
                quote = item.get("quote")
                if not isinstance(quote, str) or not (1 <= len(quote) <= 200):
                    raise AppError("E_FIELD_INVALID", detail={"sub": "quotes"})
                normalized_quotes.append(
                    {"paper_id": paper_id, "page": page, "para": para, "quote": quote}
                )
        trigger_source = body.get("trigger_source") or "api"
        if trigger_source not in ("button", "natural_language", "test_script", "api"):
            raise AppError("E_FIELD_INVALID", detail="trigger_source 取值非法")
        environment = body.get("environment") or "production"
        if environment not in ("production", "test"):
            raise AppError("E_FIELD_INVALID", detail="environment 取值非法")
        filters = body.get("filters")
        if filters is not None and not isinstance(filters, dict):
            raise AppError("E_FIELD_INVALID", detail="filters 需为对象")
        if body.get("conversational") is True and action is None:
            from app import conversation_service
            return 200, conversation_service.dispatch(
                batch_id, text, paper_ids=paper_ids, history=body.get("history"),
                quotes=normalized_quotes, environment=environment,
            )
        result = agent_service.dispatch_agent(
            batch_id,
            text=text,
            action=action,
            paper_ids=paper_ids,
            trigger_source=trigger_source,
            force_regenerate=bool(body.get("force_regenerate")),
            filters=filters,
            environment=environment,
            quotes=normalized_quotes,
            model_reading=True,
        )
        status = 200
        if result.get("status") == "running" and result.get("task_id"):
            status = 202
        return status, result

    def api_agent_info(self, params, body, query):
        return agent_service.agent_info()

    def api_traces(self, params, body, query):
        trace_id = _q(query, "trace_id")
        status = _q(query, "status")
        skill_name = _q(query, "skill")
        batch_id = _q(query, "batch_id")
        environment = _q(query, "environment")
        for value, label in (
            (status, "status"),
            (skill_name, "skill"),
            (batch_id, "batch_id"),
            (environment, "environment"),
        ):
            if value is not None and not isinstance(value, str):
                raise AppError("E_FIELD_INVALID", detail=label + " 需为字符串")
        if environment is not None and environment not in ("production", "test"):
            raise AppError("E_FIELD_INVALID", detail="environment 取值非法")
        return trace_store.list_traces(
            trace_id_value=trace_id,
            status=status,
            skill_name=skill_name,
            batch_id=batch_id,
            environment=environment,
            limit=_qi(query, "limit", 50),
            offset=_qi(query, "offset", 0),
        )

    def api_trace_detail(self, params, body, query):
        trace_id = params["trace_id"]
        data = trace_store.load_trace(trace_id)
        if data is None:
            raise AppError("E_NOT_FOUND", detail="调用链不存在")
        return data


def _register(method, path, handler, name, internal=False):
    ROUTER.add(method, path, handler, name=name, internal=internal)


_register("GET", "/api/v1/health", "health", "健康检查")
_register("GET", "/api/v1/batches", "batches_list", "批次列表")
_register("POST", "/api/v1/batches", "batches_create", "创建批次")
_register("GET", "/api/v1/batches/{bid}", "batch_detail", "批次详情")
_register("DELETE", "/api/v1/batches/{bid}", "batch_delete", "删除批次")
_register("POST", "/api/v1/batches/{bid}/papers", "paper_upload", "论文入库")
_register("GET", "/api/v1/batches/{bid}/papers/{pid}", "paper_detail", "论文详情")
_register("GET", "/api/v1/batches/{bid}/papers/{pid}/source", "paper_source", "读取论文原文")
_register("DELETE", "/api/v1/batches/{bid}/papers/{pid}", "paper_remove", "移除论文")
_register(
    "POST", "/api/v1/batches/{bid}/papers/{pid}/reparse", "paper_reparse", "重新解析"
)
_register("GET", "/api/v1/tasks/{tid}", "task_detail", "任务状态")
_register("GET", "/api/v1/tasks", "tasks_list", "任务列表")
_register("POST", "/api/v1/batches/{bid}/qa", "qa", "概念问答")
_register("GET", "/api/v1/batches/{bid}/qa/records", "qa_records", "问答记录")
_register(
    "POST", "/api/v1/batches/{bid}/papers/{pid}/card", "card_create", "生成速读卡"
)
_register(
    "GET", "/api/v1/batches/{bid}/papers/{pid}/card", "card_get", "读取速读卡"
)
_register(
    "GET",
    "/api/v1/batches/{bid}/papers/{pid}/card/export",
    "card_export",
    "导出速读卡",
)
_register("POST", "/api/v1/batches/{bid}/comparisons", "comparison_create", "生成对比表")
_register(
    "GET", "/api/v1/batches/{bid}/comparisons/{tid}", "comparison_get", "读取对比表"
)
_register(
    "GET",
    "/api/v1/batches/{bid}/comparisons/{tid}/export",
    "comparison_export",
    "导出对比表",
)
_register("GET", "/api/v1/batches/{bid}/metadata", "metadata_list", "元数据筛选")
_register(
    "PATCH",
    "/api/v1/batches/{bid}/papers/{pid}/metadata",
    "metadata_patch",
    "更正元数据",
)
_register("GET", "/api/v1/passage", "passage", "出处回查")
_register("GET", "/api/v1/storage", "storage", "容量统计")
_register("DELETE", "/api/v1/storage/records", "records_delete", "清理记录", internal=True)
_register("POST", "/api/v1/backup/export", "backup_export", "导出备份")
_register("POST", "/api/v1/backup/import", "backup_import", "导入备份")
_register("GET", "/api/v1/capabilities", "capabilities", "跨语言能力")
_register("GET", "/api/v1/settings", "settings_get", "读取设置")
_register("PATCH", "/api/v1/settings", "settings_patch", "更新设置")
_register(
    "GET",
    "/api/v1/settings/translation",
    "translation_settings_get",
    "读取双语设置",
)
_register(
    "PATCH",
    "/api/v1/settings/translation",
    "translation_settings_patch",
    "更新双语设置",
)
_register("POST", "/api/v1/translation/fill", "translation_fill", "按需补译")
_register(
    "DELETE",
    "/api/v1/batches/{bid}/translations",
    "translation_purge",
    "清理译文缓存",
    internal=True,
)
_register("GET", "/api/v1/settings/model", "model_get", "读取模型配置")
_register("PUT", "/api/v1/settings/model", "model_put", "保存模型配置")
_register("DELETE", "/api/v1/settings/model", "model_delete", "删除模型配置")
_register("POST", "/api/v1/settings/model/test", "model_test", "测试模型连接")
_register("GET", "/api/v1/settings/lexicon", "lexicon_list", "术语表检索")
_register("POST", "/api/v1/settings/lexicon/entries", "lexicon_create", "新增词条")
_register("PATCH", "/api/v1/settings/lexicon/entries/{eid}", "lexicon_patch", "修改词条")
_register("DELETE", "/api/v1/settings/lexicon/entries/{eid}", "lexicon_delete", "删除词条")
_register("GET", "/api/v1/diagnostics", "diagnostics", "诊断信息")

_register("POST", "/api/v1/agent", "agent", "Agent 统一编排入口")
_register("GET", "/api/v1/agent", "agent_info", "Agent 元信息")
_register("GET", "/api/v1/traces", "traces", "Agent 调用链检索")
_register("GET", "/api/v1/traces/{trace_id}", "trace_detail", "Agent 调用链详情")


def route_table(include_internal=False):
    return ROUTER.routes(include_internal=include_internal)
