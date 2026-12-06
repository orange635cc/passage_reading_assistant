// r11 任务登记模块（spec 增量 r11 AT-01~06 / design 2.3）：
// 按批次维护已提交异步任务清单（四态+lost），提交方以闭包固定归属
// （batchId/paperIds 在 post 前固化，任何路径不读 route/appState）。
// 零 DOM 依赖、pollTask/fetch 可注入（node --test 可直接 import）。

import { getBatchState, updateBatchState } from "./batch_state.js";

const TASK_LIMIT = 32;
const ACTIVE_STATUSES = ["submitted", "running"];

let pollTaskImpl = null;
let fetchTaskImpl = null;

export function setPollTaskAdapter(adapter) {
  pollTaskImpl = adapter;
}

export function setFetchTaskAdapter(adapter) {
  fetchTaskImpl = adapter;
}

function defaultPollTask(taskId, options) {
  // 浏览器侧由调用方注入（agent_panel/views 经 createTaskLink 注入）；
  // 未注入时抛错以暴露接线遗漏
  throw new Error("task_registry: pollTask adapter 未注入");
}

function defaultFetchTask(taskId) {
  throw new Error("task_registry: fetchTask adapter 未注入");
}

function taskKey(action, paperIds) {
  return String(action) + "|" + (paperIds || []).slice().sort().join(",");
}

export function registerTask({ batchId, taskId, action, paperIds, submittedAt }) {
  const state = getBatchState(batchId);
  const entry = {
    taskId: String(taskId),
    action: String(action || ""),
    paperIds: Array.isArray(paperIds) ? paperIds.map(String) : [],
    submittedAt: typeof submittedAt === "number" ? submittedAt : Date.now(),
    status: "submitted",
    resultRef: null,
    failureNote: null,
  };
  const tasks = state.tasks.filter((t) => t.taskId !== entry.taskId);
  tasks.push(entry);
  // 上限 32：淘汰最旧终态条目
  while (tasks.length > TASK_LIMIT) {
    const terminalIndex = tasks.findIndex(
      (t) => !ACTIVE_STATUSES.includes(t.status) && t.status !== "lost"
    );
    const removeIndex = terminalIndex >= 0 ? terminalIndex : 0;
    tasks.splice(removeIndex, 1);
  }
  updateBatchState(batchId, { tasks });
  return entry;
}

export function hasActiveTask(batchId, action, paperIds) {
  const state = getBatchState(batchId);
  const wanted = taskKey(action, paperIds);
  return state.tasks.some(
    (t) =>
      ACTIVE_STATUSES.includes(t.status) &&
      taskKey(t.action, t.paperIds) === wanted
  );
}

export function updateTaskEntry(batchId, taskId, patch) {
  const state = getBatchState(batchId);
  const tasks = state.tasks.slice();
  const index = tasks.findIndex((t) => t.taskId === String(taskId));
  if (index < 0) return null;
  const entry = Object.assign({}, tasks[index]);
  if (patch.status !== undefined) {
    const allowed = ["submitted", "running", "completed", "failed", "lost"];
    if (!allowed.includes(patch.status)) {
      throw new Error("task_registry: 非法任务状态 " + String(patch.status));
    }
    entry.status = patch.status;
  }
  if (patch.resultRef !== undefined) entry.resultRef = patch.resultRef;
  if (patch.failureNote !== undefined) entry.failureNote = patch.failureNote;
  tasks[index] = entry;
  updateBatchState(batchId, { tasks });
  return entry;
}

export function listBatchTasks(batchId) {
  return getBatchState(batchId).tasks.slice();
}

// --- 刷新恢复轮询（AT-04）与 lost 标注（AT 异常 2）---

export async function resumeBatchTasks(batchId, hooks) {
  const state = getBatchState(batchId);
  const pending = state.tasks.filter((t) => ACTIVE_STATUSES.includes(t.status));
  const pollTask = pollTaskImpl || defaultPollTask;
  const fetchTask = fetchTaskImpl || defaultFetchTask;
  const callbacks = [];

  // 恢复串行：逐个 await 首轮再并发轮询（防多任务恢复风暴）
  for (const entry of pending) {
    let first;
    try {
      first = await fetchTask(entry.taskId);
    } catch (error) {
      // 404/E_NOT_FOUND → lost（无限轮询防线）
      updateTaskEntry(batchId, entry.taskId, {
        status: "lost",
        failureNote: "任务不可恢复（服务可能已重启）",
      });
      if (hooks && hooks.onTerminal) {
        hooks.onTerminal(
          updateTaskEntry(batchId, entry.taskId, {}) ||
            Object.assign({}, entry, { status: "lost" }),
          null
        );
      }
      continue;
    }
    if (first && (first.status === "completed" || first.status === "failed")) {
      // 首轮已终态：直接收编不再轮询
      const updated = updateTaskEntry(batchId, entry.taskId, {
        status: first.status,
        failureNote:
          first.status === "failed" && first.error && first.error.message
            ? String(first.error.message)
            : undefined,
      });
      if (hooks && hooks.onTerminal) hooks.onTerminal(updated, first);
      continue;
    }
    if (first && first.status === "running") {
      updateTaskEntry(batchId, entry.taskId, { status: "running" });
    }
    // 仍在执行：重建轮询（闭包固定 batchId/taskId，不读 route）
    const closedBatchId = batchId;
    const closedTaskId = entry.taskId;
    try {
      const handle = pollTask(closedTaskId, {
        onUpdate: (task) => {
          const running = updateTaskEntry(closedBatchId, closedTaskId, {
            status: task && task.status === "completed" ? "completed" : "running",
          });
          if (hooks && hooks.onUpdate) hooks.onUpdate(closedBatchId, running);
        },
      });
      const promise = handle ? handle.promise : Promise.reject(new Error("轮询中断"));
      callbacks.push(
        promise
          .then((task) => {
            const updated = updateTaskEntry(closedBatchId, closedTaskId, {
              status: task && task.status === "failed" ? "failed" : "completed",
              failureNote:
                task && task.status === "failed" && task.error && task.error.message
                  ? String(task.error.message)
                  : undefined,
            });
            if (hooks && hooks.onTerminal) hooks.onTerminal(updated, task);
          })
          .catch(() => {
            // pollTask reject → 标 failed（原因「轮询中断」）不重试
            updateTaskEntry(closedBatchId, closedTaskId, {
              status: "failed",
              failureNote: "轮询中断",
            });
          })
      );
      if (handle && typeof handle.cancel === "function") {
        callbacks.push(() => handle.cancel());
      }
    } catch (error) {
      updateTaskEntry(batchId, entry.taskId, {
        status: "failed",
        failureNote: "轮询初始化失败",
      });
    }
  }

  // 返回 cancel：切换批次时取消轮询句柄但登记保留（AT-03）
  return function cancel() {
    for (const item of callbacks) {
      if (typeof item === "function") {
        try {
          item();
        } catch (error) {
          /* 取消失败不阻断 */
        }
      }
    }
  };
}