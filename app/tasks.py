"""任务注册表、进度与幂等键缓存。"""

import threading
import time

from core import naming
from infra import clock

IDEMPOTENCY_TTL = 24 * 3600


class TaskRegistry:
    def __init__(self):
        self._tasks = {}
        self._lock = threading.Lock()

    def create(self, task_type, paper_id=None):
        task_id = naming.task_id()
        record = {
            "task_id": task_id,
            "type": task_type,
            "paper_id": paper_id,
            "status": "pending",
            "created_at": clock.now_iso(),
            "started_at": None,
            "finished_at": None,
            "error": None,
            "result": None,
            "retry": 0,
            "progress": {},
        }
        with self._lock:
            self._tasks[task_id] = record
        return record

    def update_progress(self, task_id, progress):
        with self._lock:
            record = self._tasks.get(task_id)
            if record:
                record["status"] = "running"
                if record.get("started_at") is None:
                    record["started_at"] = clock.now_iso()
                record["progress"].update(progress or {})

    def set_result(self, task_id, status, error=None, result=None):
        with self._lock:
            record = self._tasks.get(task_id)
            if record:
                record["status"] = status
                record["finished_at"] = clock.now_iso()
                record["error"] = error
                if result is not None:
                    record["result"] = result
                if status == "failed":
                    record["retry"] = int(record.get("retry", 0)) + 1

    def get(self, task_id):
        with self._lock:
            record = self._tasks.get(task_id)
            return dict(record) if record else None

    def list(self):
        with self._lock:
            return [dict(item) for item in self._tasks.values()]


class IdempotencyCache:
    def __init__(self):
        self._data = {}
        self._lock = threading.Lock()

    def get(self, key):
        if not key:
            return None
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            if item["expires"] <= time.time():
                self._data.pop(key, None)
                return None
            return item["result"]

    def put(self, key, result):
        if not key:
            return
        with self._lock:
            self._data[key] = {"result": result, "expires": time.time() + IDEMPOTENCY_TTL}

    def cleanup(self):
        now = time.time()
        with self._lock:
            for key in [k for k, v in self._data.items() if v["expires"] <= now]:
                self._data.pop(key, None)


TASKS = TaskRegistry()
IDEMPOTENCY = IdempotencyCache()


def create_task(task_type, paper_id=None):
    return TASKS.create(task_type, paper_id)


def update_progress(task_id, progress):
    TASKS.update_progress(task_id, progress)


def set_result(task_id, status, error=None, result=None):
    TASKS.set_result(task_id, status, error, result)


def get_task(task_id):
    return TASKS.get(task_id)


def list_tasks():
    return TASKS.list()