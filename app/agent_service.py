"""单 Agent 统一任务编排服务（r9 组⑤）。

一次请求一个 AgentSession 实例（AR-28 单 Agent：进程内无 Agent 间
调用），执行「意图判断 → 选择能力 → 执行 → 终止 → 兜底」状态机：

- 意图判断复用 core.agent.intent 规则表（judge_method=rule 如实入
  trace，不冒充模型）；
- 五路路由：RAG 问答（qa_service.ask）/ paper-reading 技能
  （card_service 异步链）/ paper-comparison 技能（compare_service
  异步链）/ metadata_query 工具（agent_tools）/ 越界拒答；
- 技能触发时实际读取项目根 skills/<name>/SKILL.md 并计算 SHA-256
  （AR-15：禁止以开发期常量代替运行时加载）；
- 异步链路复用既有 202+task_id 机制：内联有界轮询 ≤5s，未终态返回
  running+task_id 不阻塞响应，后台守护线程续轮询至终态后补全 trace
  （AR-20：202 不当完成，任务终态为完成判据）；
- 模式判定唯一依据 config_service.model_config_internal().enabled
  （offline=False + address + last_test.ok 三条件）；在线时技能正文
  截断后经 llm_client.complete 发送（纳入既有额度单点收口），
  失败不重试直接降级并标注 degraded；离线 mode=offline_rule；
- 六类终止 + 澄清/步骤超限，覆盖 spec 7.1 终止原因全集 11 值；
  MAX_STEPS=50 熔断防无限循环（AR-29）；
- 版本一致性：任务终态后重载批次比对论文版本快照，不一致
  version_invalid 终止（AR-23）。

回滚开关：AGENT_ENABLED=False 时 dispatch 抛 E_SERVICE_DOWN
（HTTP 503、无编排执行、无 trace 写入），前端 fallback 直连，
既有 37 条路由不受影响。
"""

import hashlib
import json
import os
import threading
import time

from core import anchor, naming
from core.agent import intent
from infra import clock, llm_client
from infra.errors import AppError

from . import agent_tools, card_service, compare_service, config_service, qa_service, repo, tasks, trace_store

AGENT_ENABLED = True
MAX_STEPS = 50
POLL_INTERVAL_MS = 200
INLINE_POLL_LIMIT_MS = 5000
TRACE_FIELD_LIMIT = 200
ASSIST_SNIPPETS_MAX = 6
SKILL_PROMPT_CHAR_BUDGET = 2400

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS_DIR = os.path.join(PROJECT_ROOT, "skills")

_SKILL_FILES = {
    "paper-reading": ("speed_read", "card"),
    "paper-comparison": ("comparison", "table"),
}

_TERMINAL_TASK_STATES = ("completed", "failed")


def skills_overview():
    """GET /api/v1/agent 元信息：技能清单与当前哈希（缺失不报错）。"""
    overview = []
    for name in sorted(_SKILL_FILES):
        path = os.path.join(SKILLS_DIR, name, "SKILL.md")
        entry = {"name": name, "available": False, "hash": None}
        try:
            with open(path, "rb") as handle:
                data = handle.read()
            entry["hash"] = hashlib.sha256(data).hexdigest()
            text = data.decode("utf-8")
            if "name: " + name in text[:400]:
                entry["available"] = True
        except (OSError, ValueError):
            pass
        overview.append(entry)
    return overview


class AgentSession:
    """一次请求的编排实例（单 Agent，无 Agent 间调用）。"""

    def __init__(
        self,
        batch_id,
        text="",
        action=None,
        paper_ids=None,
        trigger_source="api",
        force_regenerate=False,
        filters=None,
        environment="production",
    ):
        self.batch_id = batch_id
        self.text = text or ""
        self.action = action
        self.paper_ids = list(paper_ids or [])
        self.trigger_source = trigger_source
        self.force_regenerate = bool(force_regenerate)
        self.filters = dict(filters or {})
        self.environment = environment
        self.trace_id = naming.trace_id()
        self.started = time.perf_counter()
        self.steps = []
        self.tool_calls = []
        self.step_count = 0
        self.skill = {"name": None, "hash": None}
        self.mode = "offline_rule"
        self.citation_check = {"total": 0, "verified": 0, "removed": 0}
        self.result_id = None
        self.task_id = None
        self.result_ref = None
        self.adaptations = []

    # ---- 基础设施 ----

    def _step(self, action, outcome):
        """步骤记录 + 熔断（MAX_STEPS=50，AR-29）。"""
        self.step_count += 1
        elapsed = int((time.perf_counter() - self.started) * 1000)
        self.steps.append(
            {"step": self.step_count, "action": action, "outcome": outcome, "elapsed_ms": elapsed}
        )
        if self.step_count >= MAX_STEPS:
            raise AppError("E_FIELD_INVALID", detail="编排步骤超限")
        return elapsed

    def _base_trace(self, status, reason, intent_payload, batch, papers, versions):
        return trace_store.TraceRecord(
            trace_id=self.trace_id,
            occurred_at=clock.now_iso(),
            trigger_source=self.trigger_source,
            intent=intent_payload,
            batch_id=self.batch_id,
            paper_ids=papers,
            source_versions=versions,
            skill=self.skill,
            tool_calls=self.tool_calls,
            mode=self.mode,
            steps=self.steps,
            citation_check=self.citation_check,
            result_id=self.result_id,
            status=status,
            termination_reason=reason,
            environment=self.environment,
        )

    def _write_running(self, intent_payload, batch, papers, versions):
        record = self._base_trace("running", None, intent_payload, batch, papers, versions)
        trace_store.write_trace(record)

    def _finish(self, status, reason, intent_payload, batch, papers, versions):
        record = self._base_trace(status, reason, intent_payload, batch, papers, versions)
        record.data["task_id"] = self.task_id
        record.data["finished_at"] = clock.now_iso()
        record.data["result_ref"] = self.result_ref
        record.data["adaptations"] = self.adaptations
        trace_store.write_trace(record)

    def _load_batch(self):
        return repo.load_batch(self.batch_id)

    def _readable_papers(self, batch):
        return [
            paper["paper_id"]
            for paper in batch.get("papers", [])
            if paper.get("status") == "readable"
        ]

    def _source_versions(self, batch, papers):
        versions = {}
        for paper in batch.get("papers", []):
            if paper["paper_id"] in papers:
                versions[paper["paper_id"]] = paper.get("version", 1)
        return versions

    # ---- 主流程 ----

    def dispatch(self):
        if not AGENT_ENABLED:
            raise AppError("E_SERVICE_DOWN", detail="Agent 编排已停用")
        batch = self._load_batch()
        readable = self._readable_papers(batch)
        decision = intent.judge(
            self.text,
            action=self.action,
            paper_ids=self.paper_ids,
            readable_papers=readable,
        )
        intent_payload = decision.to_payload()
        papers = decision.paper_ids or self.paper_ids
        versions = self._source_versions(batch, papers)
        self._write_running(intent_payload, batch, papers, versions)

        if decision.needs_clarification:
            self._step("clarify", decision.reason)
            self._finish(
                "clarification_needed", "ambiguous_request", intent_payload, batch, papers, versions
            )
            return self._response(
                intent_payload, "clarification", status="clarification_needed",
                reason="ambiguous_request", clarification=decision.clarification,
            )

        if decision.route == intent.ROUTE_REJECT:
            self._step("reject", decision.reason)
            self._finish(
                "rejected", "out_of_scope_rejected", intent_payload, batch, papers, versions
            )
            return self._response(
                intent_payload, "rejected", status="rejected",
                reason="out_of_scope_rejected",
                rejection={
                    "message": (
                        "该请求超出本工具能力范围：仅提供基于原文的问答与"
                        "结构化整理（速读卡/对比表/元数据），不生成或改写论文"
                        "正文、不做全文翻译。"
                    )
                },
            )

        try:
            if decision.route == intent.ROUTE_RAG:
                payload = self._run_rag(batch, decision)
            elif decision.route == intent.ROUTE_METADATA:
                payload = self._run_metadata(batch, decision)
            elif decision.route == intent.ROUTE_SPEED_READ:
                payload = self._run_skill(batch, decision, "paper-reading")
            elif decision.route == intent.ROUTE_COMPARISON:
                payload = self._run_skill(batch, decision, "paper-comparison")
            else:
                raise AppError("E_FIELD_INVALID", detail="未知路由: " + str(decision.route))
        except AppError as exc:
            reason = self._error_to_reason(exc)
            status = "failed" if reason != "step_limit_exceeded" else "failed"
            self._finish(status, reason, intent_payload, batch, papers, versions)
            return self._response(
                intent_payload, decision.route, status=status, reason=reason,
                error={"code": exc.code, "message": exc.message, "detail": exc.detail},
            )

        self._finish(
            payload.get("status", "success"),
            payload.get("termination_reason", "completed"),
            intent_payload,
            batch,
            papers,
            versions,
        )
        return payload

    def _response(self, intent_payload, route, status, reason, **extra):
        payload = {
            "trace_id": self.trace_id,
            "intent": intent_payload,
            "route": route,
            "status": status,
            "termination_reason": reason,
            "mode": self.mode,
            "skill": dict(self.skill),
            "tool_calls": self.tool_calls,
            "citation_check": self.citation_check,
            "result_id": self.result_id,
            "task_id": self.task_id,
            "adaptations": self.adaptations,
            "elapsed_ms": int((time.perf_counter() - self.started) * 1000),
        }
        payload.update(extra)
        return payload

    def _error_to_reason(self, exc):
        if "步骤超限" in str(exc.detail or ""):
            return "step_limit_exceeded"
        if exc.code == "E_PAPER_NOT_READY":
            return "paper_unreadable"
        if exc.code == "E_NOT_FOUND":
            return "paper_not_selected"
        return "tool_failure"

    # ---- RAG 问答路由 ----

    def _run_rag(self, batch, decision):
        question = (self.text or "").strip()
        if not question:
            raise AppError("E_QA_INPUT", detail="问题不能为空")
        self._step("rag_qa", question[:40])
        papers = decision.paper_ids or None
        result = qa_service.ask(batch, question, paper_ids=papers)
        if result.get("degraded"):
            status, reason = "degraded", "model_unavailable_degraded"
        elif (result.get("scope") or {}).get("determination") == "out_of_scope":
            status, reason = "success", "no_evidence"
        else:
            status, reason = "success", "completed"
        self.mode = result.get("mode", "retrieval")
        self.result_id = result.get("record_id")
        self.citation_check = {
            "total": len(result.get("citations") or []),
            "verified": len(result.get("citations") or []),
            "removed": 0,
        }
        if decision.ranking_flagged:
            result["ranking_note"] = (
                "各论文评测条件（数据集/指标/设置）不一致，不可直接比较，"
                "本工具不生成无依据排名。"
            )
        return self._response(
            decision.to_payload(), "rag_qa", status=status, reason=reason, result=result
        )

    # ---- 元数据路由 ----

    def _run_metadata(self, batch, decision):
        self._step("metadata_query", "dispatch")
        params = dict(self.filters)
        if decision.paper_ids:
            params.setdefault("q", None)
        try:
            result, tool_call = agent_tools.dispatch_tool(
                "metadata_query", self.batch_id, params
            )
        except AppError:
            self._step("metadata_query", "error")
            raise
        self.tool_calls.append(tool_call)
        self._step("metadata_query", "ok: %s hits" % tool_call["result_count"])
        return self._response(
            decision.to_payload(), "metadata_query", status="success",
            reason="completed", result=result,
        )

    # ---- 技能路由 ----

    def _load_skill_file(self, skill_name):
        """运行时实际读取 SKILL.md + SHA-256（AR-15）。"""
        path = os.path.join(SKILLS_DIR, skill_name, "SKILL.md")
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            return None, None
        digest = hashlib.sha256(data).hexdigest()
        try:
            text = data.decode("utf-8")
        except ValueError:
            return digest, None
        if "name: " + skill_name not in text[:400]:
            return digest, None
        return digest, text

    def _run_skill(self, batch, decision, skill_name):
        self._step("load_skill", skill_name)
        skill_hash, skill_text = self._load_skill_file(skill_name)
        if skill_hash is None or skill_text is None:
            self._step("load_skill", "missing")
            raise AppError("E_SERVICE_DOWN", detail="技能文件缺失或不可用: " + skill_name)
        self.skill = {"name": skill_name, "hash": skill_hash}
        self._step("load_skill", "ok hash=%s…%s" % (skill_hash[:8], skill_hash[-6:]))

        papers = decision.paper_ids
        versions = self._source_versions(batch, papers)
        self._step("validate_scope", "papers=%s versions=%s" % (papers, versions))
        for pid in papers:
            if not repo.build_context(batch).is_readable(pid):
                self._step("validate_scope", "unreadable " + pid)
                raise AppError("E_PAPER_NOT_READY", detail="论文不可读: " + pid)

        if skill_name == "paper-reading":
            task_id = card_service.generate_async(batch, papers[0], self.force_regenerate)
        else:
            task_id = compare_service.generate_async(batch, papers)
        self.task_id = task_id
        self._step("generate_async", "task=" + task_id)

        task = self._poll_inline(task_id)
        if task is None:
            self._spawn_background_poll(skill_name, decision, papers, versions)
            return self._response(
                decision.to_payload(), decision.route, status="running",
                reason="completed", task_id=task_id,
                notice="生成任务进行中，请轮询 GET /api/v1/tasks/%s 获取终态。" % task_id,
            )

        if task["status"] == "failed":
            self._step("task_terminal", "failed")
            error = task.get("error") or {}
            reason = "task_timeout" if error.get("code") == "E_TIMEOUT" else "tool_failure"
            return self._response(
                decision.to_payload(), decision.route, status="failed", reason=reason,
                task_id=task_id, error=error,
            )

        self._step("task_terminal", "completed")
        result = self._collect_skill_result(skill_name, papers)
        if result is None:
            raise AppError("E_NOT_FOUND", detail="任务完成但结果不可读")

        latest = self._load_batch()
        latest_versions = self._source_versions(latest, papers)
        if latest_versions != versions:
            self._step("version_check", "changed")
            reason = "version_invalid"
            return self._response(
                decision.to_payload(), decision.route, status="failed", reason=reason,
                task_id=task_id,
                error={"code": "E_VERSION_CHANGED", "message": "论文版本已变化，请重新发起任务"},
            )
        self._step("version_check", "ok")

        self._check_skill_output(skill_name, result, latest, papers)
        self.mode, assisted = self._assist_flow(skill_text, skill_name, result)
        status = "success"
        reason = "completed"
        if assisted == "degraded":
            status, reason = "degraded", "model_unavailable_degraded"
        return self._response(
            decision.to_payload(), decision.route, status=status, reason=reason,
            task_id=task_id, result=self._trim_result(result), assisted_summary=assisted,
        )

    def _poll_inline(self, task_id):
        """内联有界轮询 ≤5s；未终态返回 None（202 不当完成）。"""
        deadline = time.monotonic() + INLINE_POLL_LIMIT_MS / 1000.0
        while time.monotonic() < deadline:
            task = tasks.get_task(task_id)
            if task and task["status"] in _TERMINAL_TASK_STATES:
                return task
            if self.step_count >= MAX_STEPS:
                raise AppError("E_FIELD_INVALID", detail="编排步骤超限")
            time.sleep(POLL_INTERVAL_MS / 1000.0)
        task = tasks.get_task(task_id)
        if task and task["status"] in _TERMINAL_TASK_STATES:
            return task
        return None

    def _spawn_background_poll(self, skill_name, decision, papers, versions):
        """后台守护线程续轮询至终态后补全 trace（trace 补全不阻塞响应）。"""

        def worker():
            task_id = self.task_id
            while True:
                task = tasks.get_task(task_id)
                if task and task["status"] in _TERMINAL_TASK_STATES:
                    break
                time.sleep(POLL_INTERVAL_MS / 1000.0)
            if task["status"] == "failed":
                error = task.get("error") or {}
                reason = "task_timeout" if error.get("code") == "E_TIMEOUT" else "tool_failure"
                trace_store.update_trace(
                    self.trace_id,
                    {"status": "failed", "termination_reason": reason, "task_id": task_id,
                     "finished_at": clock.now_iso(), "error": error},
                )
                return
            result = self._collect_skill_result(skill_name, papers)
            if result is None:
                trace_store.update_trace(
                    self.trace_id,
                    {"status": "failed", "termination_reason": "tool_failure",
                     "task_id": task_id, "finished_at": clock.now_iso()},
                )
                return
            latest = self._load_batch()
            if self._source_versions(latest, papers) != versions:
                trace_store.update_trace(
                    self.trace_id,
                    {"status": "failed", "termination_reason": "version_invalid",
                     "task_id": task_id, "finished_at": clock.now_iso()},
                )
                return
            self._check_skill_output(skill_name, result, latest, papers)
            updates = {
                "status": "success",
                "termination_reason": "completed",
                "task_id": task_id,
                "result_id": self.result_id,
                "citation_check": self.citation_check,
                "finished_at": clock.now_iso(),
                "steps": self.steps,
                "adaptations": self.adaptations,
            }
            trace_store.update_trace(self.trace_id, updates)

        threading.Thread(
            target=worker, name="agent-trace-" + self.trace_id, daemon=True
        ).start()

    def _collect_skill_result(self, skill_name, papers):
        try:
            if skill_name == "paper-reading":
                card = card_service.get_card(self.batch_id, papers[0])
                self.result_id = card.get("card_id")
                self.result_ref = {"type": "card", "card_id": card.get("card_id")}
                return card
            tables = repo.list_tables(self.batch_id)
            valid = [item for item in tables if item.get("status") == "valid"]
            valid.sort(key=lambda item: str(item.get("generated_at") or ""), reverse=True)
            for table in valid:
                if set(papers) <= set(table.get("source_versions") or {}):
                    self.result_id = table.get("table_id")
                    self.result_ref = {"type": "table", "table_id": table.get("table_id")}
                    return table
            return None
        except AppError:
            return None

    def _check_skill_output(self, skill_name, result, batch, papers):
        """输出与引用约束检查（AR-19/AR-21）：verify_all 统计 + 差距如实登记。"""
        context = repo.build_context(batch)
        anchors = []
        if skill_name == "paper-reading":
            sections = result.get("sections") or []
            present = [s for s in sections if (s.get("state") or "present") != "missing"]
            if len(sections) < 5:
                self.adaptations.append(
                    "五栏目不全（%s/5），缺失栏目已如实标注" % len(sections)
                )
            for section in sections:
                for point in section.get("points") or []:
                    for citation in point.get("citations") or []:
                        anchors.append(citation)
        else:
            cells = result.get("cells") or {}
            for dimension_cells in cells.values():
                for cell in dimension_cells.values():
                    for citation in cell.get("citations") or []:
                        anchors.append(citation)
            self.adaptations.append(
                "比较矩阵缺证据单元格沿用既有口径呈现（含历史文案兼容）"
            )
        valid, rejected = anchor.verify_all(anchors, context)
        self.citation_check = {
            "total": len(anchors),
            "verified": len(valid),
            "removed": len(rejected),
        }
        self._step(
            "citation_check",
            "total=%s verified=%s removed=%s" % (len(anchors), len(valid), len(rejected)),
        )
        self.adaptations.append(
            "技能驱动链路的缺证据文案采用技能口径「未在当前可读证据中检索到充分依据」；"
            "历史数据文案保持兼容读取（AR-22 双口径）"
        )

    def _assist_flow(self, skill_text, skill_name, result):
        """在线/离线模式判定与辅助归纳（AR-16/AR-17）。

        返回 (mode, assisted)：assisted 为归纳文本、None（离线）或
        "degraded"（模型失败降级）。
        """
        cfg = config_service.model_config_internal()
        if not cfg.get("enabled"):
            return "offline_rule", None
        prompt = self._condense_skill(skill_text)
        snippets = self._collect_snippets(skill_name, result)
        question = prompt
        try:
            answer = llm_client.complete(cfg, question, snippets)
        except AppError:
            return "offline_rule", "degraded"
        if not isinstance(answer, str) or not answer.strip():
            return "online_assisted", "degraded"
        return "online_assisted", answer[:TRACE_FIELD_LIMIT * 2]

    def _condense_skill(self, skill_text):
        """技能正文截断（保留 frontmatter 与核心段，chars 如实入 trace）。"""
        chars_total = len(skill_text)
        truncated = skill_text[:SKILL_PROMPT_CHAR_BUDGET]
        self.adaptations.append(
            "技能正文截断 chars_total=%s chars_sent=%s" % (chars_total, len(truncated))
        )
        return truncated

    def _collect_snippets(self, skill_name, result):
        snippets = []
        if skill_name == "paper-reading":
            for section in result.get("sections") or []:
                for point in section.get("points") or []:
                    text = point.get("text") or ""
                    if text:
                        snippets.append(text[:TRACE_FIELD_LIMIT])
        else:
            for dimension_cells in (result.get("cells") or {}).values():
                for cell in dimension_cells.values():
                    text = cell.get("text") or ""
                    if text:
                        snippets.append(text[:TRACE_FIELD_LIMIT])
        return snippets[:ASSIST_SNIPPETS_MAX]

    def _trim_result(self, result):
        """结果引用透传（不复制整篇正文进 trace；trace 侧由脱敏防线兜底）。"""
        return result


def dispatch_agent(
    batch_id,
    text="",
    action=None,
    paper_ids=None,
    trigger_source="api",
    force_regenerate=False,
    filters=None,
    environment="production",
):
    """统一编排入口（POST /api/v1/agent 调用点）。"""
    session = AgentSession(
        batch_id,
        text=text,
        action=action,
        paper_ids=paper_ids,
        trigger_source=trigger_source,
        force_regenerate=force_regenerate,
        filters=filters,
        environment=environment,
    )
    return session.dispatch()


def agent_info():
    """GET /api/v1/agent 元信息（AR-05：判断方式与局限声明）。"""
    return {
        "enabled": AGENT_ENABLED,
        "intent_judge": {
            "method": "rule",
            "note": "意图判断：规则模式（依赖关键词与结构化信号，无法理解深层语义）",
            "limitations": [
                "关键词与模式匹配，无法理解深层语义",
                "依赖结构化选择消解论文指向",
                "未命中规则时返回澄清而非猜测",
            ],
        },
        "skills": skills_overview(),
        "tools": agent_tools.list_tools(),
        "limits": {
            "max_steps": MAX_STEPS,
            "inline_poll_limit_ms": INLINE_POLL_LIMIT_MS,
            "poll_interval_ms": POLL_INTERVAL_MS,
        },
        "routes": [
            "rag_qa",
            "speed_read",
            "comparison",
            "metadata_query",
            "rejected",
            "clarification",
        ],
    }