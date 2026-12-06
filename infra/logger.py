"""结构化日志与敏感字段脱敏。"""

import logging
from logging.handlers import RotatingFileHandler
import os

REDACT_KEYS = {"authorization", "api_key", "token", "credential"}
LOGGER_NAME = "passage_reading"
_logger = None

_FMT = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")


def _build(level):
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    logger.handlers.clear()
    logger.propagate = False
    return logger


def setup_logger(data_dir, level="INFO"):
    global _logger
    level_value = getattr(logging, str(level).upper(), logging.INFO)
    logger = _build(level_value)
    con = logging.StreamHandler()
    con.setFormatter(_FMT)
    logger.addHandler(con)
    log_dir = os.path.join(data_dir, "logs")
    os.makedirs(log_dir, exist_ok=True)
    fh = RotatingFileHandler(
        os.path.join(log_dir, "server.log"),
        maxBytes=5 * 1024 * 1024,
        backupCount=10,
        encoding="utf-8",
    )
    fh.setFormatter(_FMT)
    logger.addHandler(fh)
    _logger = logger
    return logger


def get_logger():
    global _logger
    if _logger is None:
        logger = logging.getLogger(LOGGER_NAME)
        if not logger.handlers:
            logger.addHandler(logging.NullHandler())
        _logger = logger
    return _logger


def redact(mapping):
    out = {}
    for key, value in mapping.items():
        if str(key).lower() in REDACT_KEYS:
            out[key] = "***"
        else:
            out[key] = value
    return out


def request_logged(interface, code, elapsed):
    get_logger().info(
        "request interface=%s code=%s elapsed_ms=%s", interface, code, elapsed
    )


def log_exception():
    get_logger().exception("unhandled exception")