"""单写者串行队列：所有落盘操作经此串行执行。"""

import queue
import threading

from . import logger
from .errors import AppError


class Writer:
    def __init__(self):
        self._queue = queue.Queue()
        self._stop = False
        self._lock = threading.Lock()
        self._concurrent = 0
        self._max_concurrent = 0
        self._done = 0
        self._failed = 0
        self._thread = threading.Thread(target=self._run, name="single-writer", daemon=True)
        self._thread.start()

    def submit(self, fn, meta=None):
        if self._stop:
            raise AppError("E_SERVICE_DOWN", detail="写入队列已关闭")
        item = {
            "fn": fn,
            "meta": meta or {},
            "done": threading.Event(),
            "result": None,
            "error": None,
        }
        self._queue.put(item)
        return item

    def wait(self, item, timeout=None):
        if not item["done"].wait(timeout):
            raise AppError("E_TIMEOUT", detail="等待写入完成超时")
        if item["error"] is not None:
            raise item["error"]
        return item["result"]

    def run_sync(self, fn, meta=None, timeout=None):
        if threading.current_thread() is self._thread:
            return fn()
        return self.wait(self.submit(fn, meta), timeout)

    def _run(self):
        while True:
            try:
                item = self._queue.get(timeout=0.2)
            except queue.Empty:
                if self._stop:
                    break
                continue
            with self._lock:
                self._concurrent += 1
                self._max_concurrent = max(self._max_concurrent, self._concurrent)
            try:
                item["result"] = item["fn"]()
                with self._lock:
                    self._done += 1
            except Exception as exc:  # noqa: BLE001
                item["error"] = exc
                with self._lock:
                    self._failed += 1
                logger.get_logger().warning("writer task failed: %s", exc)
            finally:
                with self._lock:
                    self._concurrent -= 1
                item["done"].set()
                self._queue.task_done()
            if self._stop and self._queue.empty():
                break

    def shutdown(self, timeout=5):
        self._stop = True
        self._thread.join(timeout)
        while True:
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                break
            if not item["done"].is_set():
                item["error"] = AppError("E_PARSE_INTERRUPTED", detail="服务关停，任务未开始")
                item["done"].set()
            self._queue.task_done()

    def stats(self):
        with self._lock:
            return {
                "queued": self._queue.qsize(),
                "concurrent": self._concurrent,
                "max_concurrent": self._max_concurrent,
                "done": self._done,
                "failed": self._failed,
            }

WRITER = Writer()
