"""HTTP 服务：仅回环绑定、端口顺延与优雅关停。"""

import threading
import time
from http.server import ThreadingHTTPServer

from infra import clock
from infra.errors import AppError

from .handler import ApiHandler

MAX_THREADS = 16
PORT_SCAN = 20


class AppServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32

    def __init__(self, address, handler, static_version="00000000"):
        self._slots = threading.BoundedSemaphore(MAX_THREADS)
        self.started_at = clock.now_iso()
        self.static_version = static_version
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        self._slots.acquire()
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def wait_idle(self, timeout=5.0):
        deadline = time.time() + timeout
        gained = 0
        while gained < MAX_THREADS:
            remaining = deadline - time.time()
            if remaining <= 0:
                break
            if not self._slots.acquire(timeout=remaining):
                break
            gained += 1
        for _ in range(gained):
            self._slots.release()
        return gained == MAX_THREADS


def bind_with_fallback(host, port, explicit=False, static_version="00000000"):
    candidates = [port] if explicit else range(port, port + PORT_SCAN)
    last_error = None
    for candidate in candidates:
        try:
            return AppServer((host, candidate), ApiHandler, static_version=static_version)
        except OSError as exc:
            last_error = exc
    raise AppError(
        "E_PORT_IN_USE",
        detail={"port": port, "scanned": 1 if explicit else PORT_SCAN, "last_error": str(last_error)},
    )


def shutdown_gracefully(server, timeout=5.0):
    try:
        server.shutdown()
    except Exception:  # noqa: BLE001
        pass
    drained = server.wait_idle(timeout)
    server.server_close()
    return {"drained": drained}