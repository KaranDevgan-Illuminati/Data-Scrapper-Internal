"""
Function-level tracing utilities.

- `@traced` decorator:
    * logs entry with (redacted) args, exit with duration, exception with stack
    * works on sync and async functions
    * accepts optional component name / log level overrides
- `redact()` masks sensitive keys in dicts for safe logging

Usage:
    from .tracing import traced
    @traced("renderer")
    async def render(...): ...

Everything funnels into standard logging, so centralized config in
`logging_config.py` controls output.
"""
from __future__ import annotations
import asyncio
import functools
import inspect
import logging
import time
import uuid
from typing import Any, Callable

SENSITIVE_KEYS = {"authorization", "cookie", "password", "token",
                  "api_key", "apikey", "secret", "x-api-key"}


def redact(obj: Any, _depth: int = 0) -> Any:
    if _depth > 4:
        return "<...>"
    if isinstance(obj, dict):
        return {k: ("***" if str(k).lower() in SENSITIVE_KEYS else redact(v, _depth + 1))
                for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact(v, _depth + 1) for v in obj[:20]] + (["..."] if len(obj) > 20 else [])
    if isinstance(obj, str):
        return obj if len(obj) < 300 else obj[:280] + f"...<+{len(obj)-280}>"
    return obj


def _args_preview(func: Callable, args: tuple, kwargs: dict) -> dict:
    try:
        sig = inspect.signature(func)
        bound = sig.bind_partial(*args, **kwargs)
        bound.apply_defaults()
        return {k: redact(v) for k, v in bound.arguments.items()
                if k not in ("self", "cls", "db")}
    except Exception:
        return {"args": redact(list(args)), "kwargs": redact(kwargs)}


def traced(component: str | None = None, level: int = logging.DEBUG):
    """
    Decorator. Logs:
      - DEBUG  func entry with args preview + span_id
      - DEBUG  func exit  with duration_ms
      - ERROR  on exception with stack + span_id + duration_ms
    """
    def wrap(func: Callable):
        comp = component or func.__module__.replace("app.", "")
        log = logging.getLogger("illuminati." + comp)
        fq = f"{func.__module__}.{func.__qualname__}"

        if asyncio.iscoroutinefunction(func):
            @functools.wraps(func)
            async def awrapper(*args, **kwargs):
                span = uuid.uuid4().hex[:8]
                t0 = time.perf_counter()
                log.log(level, "→ %s span=%s args=%s", fq, span,
                        _args_preview(func, args, kwargs))
                try:
                    out = await func(*args, **kwargs)
                    dt = (time.perf_counter() - t0) * 1000
                    log.log(level, "← %s span=%s dur=%.1fms OK", fq, span, dt)
                    return out
                except Exception as e:
                    dt = (time.perf_counter() - t0) * 1000
                    log.exception("✗ %s span=%s dur=%.1fms %s: %s",
                                  fq, span, dt, type(e).__name__, e)
                    raise
            return awrapper

        @functools.wraps(func)
        def swrapper(*args, **kwargs):
            span = uuid.uuid4().hex[:8]
            t0 = time.perf_counter()
            log.log(level, "→ %s span=%s args=%s", fq, span,
                    _args_preview(func, args, kwargs))
            try:
                out = func(*args, **kwargs)
                dt = (time.perf_counter() - t0) * 1000
                log.log(level, "← %s span=%s dur=%.1fms OK", fq, span, dt)
                return out
            except Exception as e:
                dt = (time.perf_counter() - t0) * 1000
                log.exception("✗ %s span=%s dur=%.1fms %s: %s",
                              fq, span, dt, type(e).__name__, e)
                raise
        return swrapper
    return wrap
