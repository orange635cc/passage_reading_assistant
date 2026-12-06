import { el } from "../dom.js";
import {
  del,
  get,
  post,
  pollTask,
  describeError,
  purgeTranslations,
} from "../api.js";
import { bus } from "../context.js";
import { confirmDialog } from "../components/confirm.js";
import { emptyState, errorState } from "../components/empty.js";
import { toastError, toastSuccess, toastWarn } from "../components/toast.js";
import { fmtBytes, fmtRatio, fmtTime } from "../fmt.js";

function levelText(level) {
  if (level === "blocked") return "已达阻断线（≥95%）";
  if (level === "warn") return "接近上限（≥80%）";
  return "正常";
}

function taskResult(statusNode, task) {
  if (task.status === "failed") {
    statusNode.replaceChildren(
      el("div", { class: "small", style: { color: "var(--danger)" }, text: describeError(task.error) })
    );
    return;
  }
  statusNode.replaceChildren(
    el("div", { class: "small muted", text: "任务已完成，时间：" + fmtTime(task.finished_at) })
  );
}

export async function mount(container) {
  const page = el("section", { class: "stack" });
  container.replaceChildren(page);
  page.appendChild(
    el("div", { class: "page-head" }, [
      el("div", { class: "grow" }, [
        el("h1", { text: "存储与备份" }),
        el("p", { class: "page-sub", text: "查看容量占用、清理批次与记录，以及导出 / 导入工作区备份。" }),
      ]),
    ])
  );

  const summary = el("div", { class: "stack" });
  const batchesPanel = el("div", { class: "panel" }, [
    el("div", { class: "panel-head" }, [el("h2", { text: "按批次占用" })]),
  ]);
  const recordsPanel = el("div", { class: "panel" }, [
    el("div", { class: "panel-head" }, [el("h2", { text: "记录清理" })]),
  ]);
  const backupPanel = el("div", { class: "panel" }, [
    el("div", { class: "panel-head" }, [el("h2", { text: "备份" })]),
  ]);

  const load = async () => {
    try {
      const data = await get("/api/v1/storage");
      const level = data.level || "normal";
      const cache = data.translation_cache || {};
      const cacheQuota = cache.quota || {};
      const cacheHint = el("div", { class: "row small muted" }, [
        el("span", { text: "译文缓存 " + fmtBytes(cache.bytes) }),
        el("span", { text: "条数 " + (cache.entries || 0) }),
        el("span", { text: "命中率 " + fmtRatio(cache.hit_rate) }),
        el("span", { text: "已淘汰 " + (cache.evicted || 0) }),
        el("span", { text: "上限 " + fmtBytes(cacheQuota.max_bytes) }),
      ]);
      const fillClass =
        level === "blocked" ? "storage-fill is-blocked" : level === "warn" ? "storage-fill is-warn" : "storage-fill";
      summary.replaceChildren(
        el("div", { class: "panel" }, [
          el("div", { class: "panel-head" }, [
            el("h2", { class: "grow", text: "容量" }),
            el("span", {
              class:
                "badge " + (level === "blocked" ? "badge-level-blocked" : level === "warn" ? "badge-level-warn" : ""),
              text: levelText(level),
            }),
          ]),
          el("div", { class: "panel-body stack" }, [
            el("div", { class: "storage-bar" }, [
              el("div", { class: fillClass, style: { width: fmtRatio(data.ratio) } }),
            ]),
            el("div", { class: "row small muted" }, [
              el("span", { text: "已用 " + fmtBytes(data.used_bytes) }),
              el("span", { text: "上限 " + fmtBytes(data.limit_bytes) }),
              el("span", { text: "占比 " + fmtRatio(data.ratio) }),
              el("span", { text: "日志 " + fmtBytes(data.logs_bytes) }),
              el("span", { text: "隔离区 " + fmtBytes(data.quarantine_bytes) }),
              el("span", { text: "磁盘剩余 " + fmtBytes(data.disk_free_bytes) }),
            ]),
            cacheHint,
            level === "warn"
              ? el("div", { class: "small", style: { color: "var(--warn)" }, text: "容量已超 80%，建议清理不再使用的批次。" })
              : null,
            level === "blocked"
              ? el("div", {
                  class: "small",
                  style: { color: "var(--danger)" },
                  text: "容量已达 95%，入库已被阻断，请先清理数据或导出备份。",
                })
              : null,
          ]),
        ])
      );

      const list = el("div", { class: "list" });
      const items = data.by_batch || [];
      if (!items.length) {
        list.appendChild(emptyState({ title: "暂无批次占用", text: "入库论文后这里会显示各批次占用。" }));
      }
      items.forEach((item) => {
        const batchCache = (cache.by_batch || {})[item.batch_id] || null;
        const purgeBtn = el("button", {
          class: "btn btn-sm",
          type: "button",
          text: "清理译文",
          title: "仅删除该批次的译文缓存，不影响原文、卡片与表格",
        });
        purgeBtn.disabled = !batchCache || !batchCache.entries;
        purgeBtn.addEventListener("click", async () => {
          const ok = await confirmDialog({
            title: "清理译文缓存",
            message:
              "将删除批次「" +
              (item.topic || item.batch_id) +
              "」的译文缓存，不影响原文、速读卡与对比表。后续需要时重新生成。",
            confirmText: "清理译文",
            danger: true,
          });
          if (!ok) return;
          try {
            const result = await purgeTranslations(item.batch_id);
            toastSuccess(
              "译文缓存已清理",
              "共 " + (result.purged_entries || 0) + " 条，释放 " + fmtBytes(result.freed_bytes || 0)
            );
            await load();
          } catch (error) {
            toastError(error);
          }
        });
        const cleanupBtn = el("button", { class: "btn btn-sm btn-danger", type: "button", text: "清理" });
        cleanupBtn.addEventListener("click", async () => {
          const ok = await confirmDialog({
            title: "清理批次",
            message:
              "将删除批次「" + (item.topic || item.batch_id) + "」的全部数据与记录，其他批次不受影响。",
            confirmText: "清理",
            danger: true,
          });
          if (!ok) return;
          try {
            await del("/api/v1/batches/" + encodeURIComponent(item.batch_id), { confirm: true });
            if (bus.getBatchId() === item.batch_id) bus.setBatch(null);
            toastSuccess("批次已清理");
            await load();
          } catch (error) {
            toastError(error);
          }
        });
        list.appendChild(
          el("div", { class: "list-item" }, [
            el("div", { class: "list-main" }, [
              el("div", { class: "list-title", text: item.topic || item.batch_id }),
              el("div", { class: "list-meta" }, [
                el("span", { class: "mono", text: item.batch_id }),
                el("span", { text: "论文 " + item.paper_count + " 篇" }),
                el("span", { text: fmtBytes(item.bytes) }),
                batchCache && batchCache.entries
                  ? el("span", { text: "译文 " + fmtBytes(batchCache.bytes) })
                  : null,
              ]),
            ]),
            el("div", { class: "row" }, [purgeBtn, cleanupBtn]),
          ])
        );
      });
      if (batchesPanel.children.length > 1) {
        batchesPanel.removeChild(batchesPanel.lastElementChild);
      }
      batchesPanel.appendChild(list);
    } catch (error) {
      summary.replaceChildren(errorState(error, { onRetry: load }));
    }
  };

  const typeSelect = el("select", { class: "select" }, [
    el("option", { value: "", text: "全部类型" }),
    el("option", { value: "qa", text: "问答记录" }),
    el("option", { value: "card", text: "速读卡记录" }),
    el("option", { value: "table", text: "对比表记录" }),
    el("option", { value: "meta_change", text: "元数据变更" }),
  ]);
  const sinceInput = el("input", { class: "input", type: "date", "aria-label": "起始日期" });
  const untilInput = el("input", { class: "input", type: "date", "aria-label": "结束日期" });
  const deleteRecordsBtn = el("button", { class: "btn btn-danger", type: "button", text: "删除记录" });
  deleteRecordsBtn.addEventListener("click", async () => {
    const ok = await confirmDialog({
      title: "删除记录",
      message: "将按所选类型与时间范围删除操作记录，删除后不可恢复。",
      confirmText: "删除",
      danger: true,
    });
    if (!ok) return;
    try {
      const data = await del("/api/v1/storage/records", {
        batch_id: bus.getBatchId(),
        record_type: typeSelect.value || null,
        since: sinceInput.value || null,
        until: untilInput.value || null,
        confirm: true,
      });
      toastSuccess("已删除 " + data.deleted + " 条记录");
      await load();
    } catch (error) {
      toastError(error);
    }
  });
  recordsPanel.appendChild(
    el("div", { class: "panel-body stack" }, [
      el("div", { class: "filter-row" }, [typeSelect, sinceInput, untilInput, deleteRecordsBtn]),
      el("p", { class: "small muted", text: "留空类型与日期将删除当前批次的全部记录；建议先导出备份。" }),
    ])
  );

  const exportPath = el("input", { class: "input", type: "text", placeholder: "例如 D:/backup/ws-20261115.zip" });
  const exportBtn = el("button", { class: "btn btn-primary", type: "button", text: "导出备份" });
  const exportStatus = el("div", { class: "small muted" });
  exportBtn.addEventListener("click", async () => {
    const target = exportPath.value.trim();
    if (!target) {
      toastWarn("请填写导出目标路径");
      return;
    }
    const ok = await confirmDialog({
      title: "导出备份",
      message: "将把批次、卡片、表格与记录打包为 ZIP（不含 PDF 与凭证）。目标路径：" + target,
      confirmText: "导出",
    });
    if (!ok) return;
    exportBtn.disabled = true;
    exportStatus.textContent = "正在导出…";
    try {
      const data = await post("/api/v1/backup/export", { target_path: target });
      const handle = pollTask(data.task_id, {
        onUpdate: (task) => {
          const progress = task.progress || {};
          exportStatus.textContent =
            "导出中 " + (progress.done || 0) + " / " + (progress.total || "?") + " 个文件";
        },
      });
      const task = await handle.promise;
      taskResult(exportStatus, task);
      if (task.status === "completed") {
        toastSuccess("备份已导出", (task.result && task.result.target) || target);
      } else {
        toastError(task.error);
      }
    } catch (error) {
      exportStatus.textContent = describeError(error);
      toastError(error);
    } finally {
      exportBtn.disabled = false;
      await load();
    }
  });

  const importPath = el("input", { class: "input", type: "text", placeholder: "备份文件绝对路径，例如 D:/backup/ws.zip" });
  const strategySelect = el("select", { class: "select" }, [
    el("option", { value: "merge", text: "合并（批次 ID 冲突则整体拒绝）" }),
    el("option", { value: "replace", text: "替换（覆盖现有数据）" }),
  ]);
  const importBtn = el("button", { class: "btn btn-danger", type: "button", text: "导入备份" });
  const importStatus = el("div", { class: "small muted" });
  importBtn.addEventListener("click", async () => {
    const source = importPath.value.trim();
    if (!source) {
      toastWarn("请填写备份文件路径");
      return;
    }
    const ok = await confirmDialog({
      title: "导入备份",
      message:
        "策略：" +
        (strategySelect.value === "replace" ? "替换现有数据" : "合并") +
        "。导入失败时现有数据零改动。来源：" +
        source,
      confirmText: "导入",
      danger: strategySelect.value === "replace",
    });
    if (!ok) return;
    importBtn.disabled = true;
    importStatus.textContent = "正在导入…";
    try {
      const data = await post("/api/v1/backup/import", {
        source_path: source,
        strategy: strategySelect.value,
        confirm: true,
      });
      const handle = pollTask(data.task_id, {
        onUpdate: (task) => {
          importStatus.textContent = "导入中 · " + ((task.progress && task.progress.stage) || "处理中");
        },
      });
      const task = await handle.promise;
      taskResult(importStatus, task);
      if (task.status === "completed") {
        toastSuccess("备份已导入");
      } else {
        toastError(task.error);
      }
    } catch (error) {
      importStatus.textContent = describeError(error);
      toastError(error);
    } finally {
      importBtn.disabled = false;
      await load();
    }
  });

  backupPanel.appendChild(
    el("div", { class: "panel-body stack" }, [
      el("div", { class: "field" }, [
        el("span", { class: "field-label", text: "导出到（不得位于数据目录内）" }),
        el("div", { class: "row" }, [exportPath, exportBtn]),
        exportStatus,
      ]),
      el("hr", { class: "divider" }),
      el("div", { class: "field" }, [
        el("span", { class: "field-label", text: "从备份导入" }),
        el("div", { class: "row" }, [importPath, strategySelect, importBtn]),
        importStatus,
      ]),
    ])
  );

  page.appendChild(summary);
  page.appendChild(batchesPanel);
  page.appendChild(recordsPanel);
  page.appendChild(backupPanel);
  await load();
  return null;
}