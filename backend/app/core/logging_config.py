"""
Centralized logging setup.

- Console handler (coloured) + rotating file handler (`logs/illuminati.log`).
- All records carry `request_id` (via contextvars) so you can grep one request.
- Set level via env ILLUMINATI_LOG_LEVEL (default INFO).  Set to DEBUG to see
  every function entry/exit/args via the @traced decorator.
- JSON mode via ILLUMINATI_LOG_JSON=1 (handy for log aggregators).

Import once at app startup via `setup_logging()`.
"""
from __future__ import annotations
import logging
import logging.handlers
import os
import sys
import json
import time
from contextvars import ContextVar

LOG_DIR = os.environ.get("ILLUMINATI_LOG_DIR", "logs")
os.makedirs(LOG_DIR, exist_ok=True)

LEVEL = os.environ.get("ILLUMINATI_LOG_LEVEL", "INFO").upper()
JSON_MODE = os.environ.get("ILLUMINATI_LOG_JSON", "0") == "1"

# Correlation ID shared across the whole request lifecycle
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class ContextFilter(logging.Filter):
    """Attach request_id (and other context) to every LogRecord."""
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class ColouredFormatter(logging.Formatter):
    COLORS = {
        "DEBUG": "\033[36m",     # cyan
        "INFO": "\033[32m",      # green
        "WARNING": "\033[33m",   # yellow
        "ERROR": "\033[31m",     # red
        "CRITICAL": "\033[1;41m",
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        col = self.COLORS.get(record.levelname, "")
        base = (
            f"{col}{record.levelname:<7}{self.RESET} "
            f"\033[90m[{record.request_id}]\033[0m "
            f"\033[35m{record.name}\033[0m:"
            f"\033[34m{record.funcName}\033[0m:"
            f"{record.lineno}  {record.getMessage()}"
        )
        if record.exc_info:
            base += "\n" + self.formatException(record.exc_info)
        return base


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "func": record.funcName,
            "line": record.lineno,
            "request_id": getattr(record, "request_id", "-"),
            "msg": record.getMessage(),
        }
        # include any extras not on LogRecord's standard attrs
        for k, v in record.__dict__.items():
            if k.startswith("_") or k in payload or k in (
                "msg", "args", "levelname", "levelno", "name", "pathname",
                "filename", "module", "exc_info", "exc_text", "stack_info",
                "lineno", "funcName", "created", "msecs", "relativeCreated",
                "thread", "threadName", "processName", "process", "request_id",
                "message", "taskName",
            ):
                continue
            try:
                json.dumps(v)
                payload[k] = v
            except Exception:
                payload[k] = str(v)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def setup_logging() -> None:
    root = logging.getLogger()
    if getattr(root, "_illuminati_setup", False):
        return
    root.setLevel(LEVEL)
    # remove default handlers so uvicorn doesn't double log
    for h in list(root.handlers):
        root.removeHandler(h)

    ctx = ContextFilter()

    # Console
    sh = logging.StreamHandler(sys.stdout)
    sh.setLevel(LEVEL)
    sh.addFilter(ctx)
    sh.setFormatter(JsonFormatter() if JSON_MODE else ColouredFormatter())
    root.addHandler(sh)

    # Rotating file (plain text, always)
    fh = logging.handlers.RotatingFileHandler(
        os.path.join(LOG_DIR, "illuminati.log"),
        maxBytes=5_000_000, backupCount=5, encoding="utf-8",
    )
    fh.setLevel("DEBUG")  # file keeps everything
    fh.addFilter(ctx)
    fh.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)-7s [%(request_id)s] %(name)s:%(funcName)s:%(lineno)d  %(message)s"
    ))
    root.addHandler(fh)

    # Rotating file for errors only
    efh = logging.handlers.RotatingFileHandler(
        os.path.join(LOG_DIR, "illuminati-errors.log"),
        maxBytes=2_000_000, backupCount=3, encoding="utf-8",
    )
    efh.setLevel("WARNING")
    efh.addFilter(ctx)
    efh.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)-7s [%(request_id)s] %(name)s:%(funcName)s:%(lineno)d  %(message)s\n"
        "%(pathname)s"
    ))
    root.addHandler(efh)

    # Tame noisy libs but keep their warnings
    for noisy in ("httpx", "httpcore", "urllib3", "asyncio",
                  "playwright", "duckduckgo_search", "readability.readability"):
        logging.getLogger(noisy).setLevel("WARNING")

    root._illuminati_setup = True
    logging.getLogger("illuminati.boot").info(
        "logging initialised level=%s json=%s dir=%s", LEVEL, JSON_MODE, LOG_DIR
    )


def get_logger(name: str) -> logging.Logger:
    """Short helper so every module can do `log = get_logger(__name__)`."""
    return logging.getLogger("illuminati." + name.replace("app.", ""))
