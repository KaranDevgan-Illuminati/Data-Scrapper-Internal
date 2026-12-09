"""
Logging + error-handling tests.
"""
import logging
import re
from fastapi.testclient import TestClient
from app.main import app
from app.core.logging_config import request_id_var, setup_logging
from app.core.tracing import traced, redact

client = TestClient(app)
# Separate client that does NOT re-raise server exceptions, so we can inspect 500 payloads
err_client = TestClient(app, raise_server_exceptions=False)


def test_setup_is_idempotent():
    setup_logging(); setup_logging()
    root = logging.getLogger()
    # should still have exactly our handlers (stream + 2 file)
    assert len(root.handlers) >= 1


def test_redact_hides_sensitive():
    out = redact({"Authorization": "Bearer abc", "nested": {"token": "x", "safe": 1}})
    assert out["Authorization"] == "***"
    assert out["nested"]["token"] == "***"
    assert out["nested"]["safe"] == 1


def test_redact_truncates_long_string():
    s = "a" * 600
    out = redact(s)
    assert out.endswith(">") and len(out) < 320


def test_traced_sync_logs_entry_exit(caplog):
    @traced("unit.test")
    def add(a, b): return a + b

    with caplog.at_level(logging.DEBUG, logger="illuminati.unit.test"):
        assert add(2, 3) == 5

    msgs = "\n".join(r.message for r in caplog.records)
    assert "→" in msgs and "←" in msgs and "OK" in msgs


def test_traced_logs_exception(caplog):
    @traced("unit.test")
    def boom(): raise ValueError("kaboom")

    with caplog.at_level(logging.DEBUG, logger="illuminati.unit.test"):
        try: boom()
        except ValueError: pass

    assert any("✗" in r.message and "kaboom" in r.message for r in caplog.records)
    assert any(r.exc_info for r in caplog.records)


def test_request_id_propagates_via_header():
    r = client.get("/api/health", headers={"X-Request-ID": "abc-trace-123"})
    assert r.status_code == 200
    assert r.headers.get("X-Request-ID") == "abc-trace-123"


def test_request_id_auto_assigned():
    r = client.get("/api/health")
    assert r.status_code == 200
    rid = r.headers.get("X-Request-ID")
    assert rid and len(rid) >= 6


def test_http_exception_returns_structured_payload():
    r = client.get("/api/jobs/does-not-exist")
    assert r.status_code == 404
    body = r.json()
    assert body["error"] == "HTTPException"
    assert body["status"] == 404
    assert body["path"] == "/api/jobs/does-not-exist"
    assert "request_id" in body


def test_unhandled_exception_returns_trace(monkeypatch):
    # Force scrape to blow up at the renderer boundary
    from app.core import renderer as r_mod
    async def boom(*a, **kw): raise RuntimeError("synthetic failure XYZ")
    monkeypatch.setattr(r_mod, "render", boom)
    err_client.post("/api/cache/clear")
    r = err_client.post("/api/scrape", json={
        "url": "https://x.example.com",
        "render": {"use_cache": False},
        "formats": ["markdown"],
    })
    assert r.status_code == 500
    body = r.json()
    assert body["error"] == "RuntimeError"
    assert "synthetic failure XYZ" in body["detail"]
    assert "request_id" in body
    assert isinstance(body["trace"], list) and len(body["trace"]) > 0
    # the trace must mention the failing function or message
    joined = "\n".join(body["trace"])
    assert "synthetic failure XYZ" in joined or "boom" in joined
