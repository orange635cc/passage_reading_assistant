"""文献阅读与整理助手启动入口。"""

import argparse
import ipaddress
import os
import signal
import sys
import threading

from infra import clock, logger
from infra.errors import AppError
from infra.store import init_workspace
from infra.store.recover import recover
from infra.writer import WRITER
from web.server import bind_with_fallback, shutdown_gracefully

MIN_PYTHON = (3, 9)
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEFAULT_DATA_DIR = "./data"
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="server.py",
        description="文献阅读与整理助手（本地运行，仅支持本机访问）",
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help="监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=None, help="监听端口，默认 8765")
    parser.add_argument("--data-dir", default=DEFAULT_DATA_DIR, help="数据目录，默认 ./data")
    parser.add_argument(
        "--traces-dir",
        default=None,
        help="Agent 调用链（trace）存储目录，默认 <数据目录>/traces",
    )
    parser.add_argument(
        "--log-level", default="INFO", choices=LOG_LEVELS, help="日志级别，默认 INFO"
    )
    return parser.parse_args(argv)


def check_python():
    if sys.version_info < MIN_PYTHON:
        print(
            "启动失败：需要 Python 3.9 或更高版本，当前为 {}.{}.{}。请升级 Python 后重试。".format(
                *sys.version_info[:3]
            )
        )
        return False
    return True


def is_loopback(host):
    if not host:
        return False
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _fail(message):
    print("启动失败：" + message)
    return 1


def main(argv=None):
    args = parse_args(argv)
    if not check_python():
        return 1
    if not is_loopback(args.host):
        return _fail(
            "监听地址 {} 不是本机回环地址，仅支持本机访问。请使用 --host 127.0.0.1。".format(
                args.host
            )
        )
    if args.port is not None and not (1 <= args.port <= 65535):
        return _fail("端口 {} 超出范围（1-65535），请使用 --port 指定其他端口。".format(args.port))
    data_dir = os.path.abspath(os.path.expanduser(args.data_dir))
    try:
        init_workspace(data_dir)
    except AppError as exc:
        return _fail(
            "数据目录不可用（{}）。请确认目录可写，或使用 --data-dir 指定其他目录。".format(
                exc.detail or exc.message
            )
        )
    logger.setup_logger(data_dir, args.log_level)
    if args.traces_dir:
        from infra.store import paths

        paths.set_traces_dir(os.path.abspath(os.path.expanduser(args.traces_dir)))
        print("trace 目录：{}".format(paths.traces_dir()))
    try:
        recover(data_dir)
    except Exception as exc:  # noqa: BLE001
        return _fail("数据目录自愈失败（{}）。请检查目录权限后重试。".format(exc))
    static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
    version = clock.static_version(static_dir)
    port = args.port if args.port is not None else DEFAULT_PORT
    try:
        httpd = bind_with_fallback(
            args.host, port, explicit=args.port is not None, static_version=version
        )
    except AppError as exc:
        hint = "请关闭占用该端口的程序，或使用 --port 指定其他端口（例如 --port 8899）。"
        if exc.code == "E_PORT_IN_USE":
            return _fail("端口 {} 已被占用。{}".format(port, hint))
        return _fail("{}。{}".format(exc.message, hint))
    actual_port = httpd.server_address[1]
    print("文献阅读与整理助手 {} 已启动".format(clock.VERSION))
    print("访问地址：http://{}:{}".format(args.host, actual_port))
    print("数据目录：{}".format(data_dir))
    print("前端版本：{}".format(version))
    print("按 Ctrl+C 停止服务")

    stop = threading.Event()

    def _request_stop(signum, frame):
        stop.set()

    signal.signal(signal.SIGINT, _request_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _request_stop)

    serving = threading.Thread(target=httpd.serve_forever, name="http-serve", daemon=True)
    serving.start()
    try:
        while not stop.wait(0.5):
            pass
    except KeyboardInterrupt:
        stop.set()
    print("正在停止服务…")
    try:
        if serving.is_alive():
            shutdown_gracefully(httpd, timeout=5.0)
        else:
            httpd.server_close()
    finally:
        serving.join(5.0)
        try:
            WRITER.shutdown(timeout=5.0)
        except Exception:  # noqa: BLE001
            pass
        for item in logger.get_logger().handlers:
            try:
                item.flush()
                item.close()
            except Exception:  # noqa: BLE001
                pass
    print("服务已停止")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())