"""
Proxy pool with round-robin rotation.
Reads from env var ILLUMINATI_PROXIES="http://u:p@host1:port,http://host2:port".
`get_proxy()` returns next proxy string or None.
"""
import os
import itertools
import threading

_lock = threading.Lock()
_pool = None
_cycle = None


def _load_pool():
    raw = os.environ.get("ILLUMINATI_PROXIES", "").strip()
    if not raw:
        return []
    return [p.strip() for p in raw.split(",") if p.strip()]


def reload():
    """Reload pool (useful in tests or after env change)."""
    global _pool, _cycle
    with _lock:
        _pool = _load_pool()
        _cycle = itertools.cycle(_pool) if _pool else None


def get_proxy(override: str | None = None) -> str | None:
    """Return next proxy from pool, or override if provided. None if no proxy."""
    if override:
        return override
    global _pool, _cycle
    if _pool is None:
        reload()
    if not _pool:
        return None
    with _lock:
        return next(_cycle)


def playwright_proxy(proxy_url: str | None) -> dict | None:
    """Convert 'http://user:pass@host:port' to Playwright proxy dict."""
    if not proxy_url:
        return None
    from urllib.parse import urlparse
    p = urlparse(proxy_url)
    out = {"server": f"{p.scheme}://{p.hostname}:{p.port}"} if p.port else {"server": proxy_url}
    if p.username:
        out["username"] = p.username
    if p.password:
        out["password"] = p.password
    return out
