"""
Error classification + retry + RenderError handling.
Uses monkeypatched _render_once so no real browser is launched.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core import renderer as r_mod
from app.core.renderer import classify_error, RenderError
from playwright._impl._errors import Error as PWError

err_client = TestClient(app, raise_server_exceptions=False)


def test_classify_http2_reset():
    e = PWError("Page.goto: net::ERR_HTTP2_PROTOCOL_ERROR at https://x")
    info = classify_error(e)
    assert info["kind"] == "anti_bot_http2_reset"
    assert "firefox" in info["hint"].lower()


def test_classify_timeout():
    e = PWError("page.goto: Timeout 30000ms exceeded")
    info = classify_error(e)
    assert info["kind"] == "navigation_timeout"


def test_classify_dns():
    e = PWError("net::ERR_NAME_NOT_RESOLVED at https://nope")
    info = classify_error(e)
    assert info["kind"] == "dns"


def test_classify_proxy():
    e = PWError("net::ERR_TUNNEL_CONNECTION_FAILED")
    info = classify_error(e)
    assert info["kind"] == "proxy_failure"


@pytest.mark.asyncio
async def test_retry_succeeds_on_second_attempt(monkeypatch):
    calls = {"n": 0}

    async def flaky(url, opts, engine, ua, proxy):
        calls["n"] += 1
        if calls["n"] == 1:
            raise PWError("net::ERR_CONNECTION_RESET")
        return {"html": "<p>ok</p>", "title": "t", "final_url": url,
                "links": [], "screenshot_path": "", "status": 200,
                "proxy_used": "", "ua_used": ua, "engine_used": engine}

    monkeypatch.setattr(r_mod, "_render_once", flaky)
    out = await r_mod.render("https://x", {"retries": 2, "retry_backoff_ms": 10})
    assert out["html"] == "<p>ok</p>"
    assert calls["n"] == 2


@pytest.mark.asyncio
async def test_retry_exhausts_then_raises_render_error(monkeypatch):
    async def always_fail(*a, **kw):
        raise PWError("Page.goto: net::ERR_HTTP2_PROTOCOL_ERROR at https://zomato.com/")

    monkeypatch.setattr(r_mod, "_render_once", always_fail)
    with pytest.raises(RenderError) as ex:
        await r_mod.render("https://zomato.com/", {"retries": 1, "retry_backoff_ms": 10})
    assert ex.value.info["kind"] == "anti_bot_http2_reset"
    assert ex.value.info["attempts"] == 2
    assert "firefox" in str(ex.value).lower()


def test_api_returns_502_with_hint_on_render_error(monkeypatch):
    async def always_fail(*a, **kw):
        raise PWError("Page.goto: net::ERR_HTTP2_PROTOCOL_ERROR at https://zomato.com/")

    monkeypatch.setattr(r_mod, "_render_once", always_fail)
    err_client.post("/api/cache/clear")
    r = err_client.post("/api/scrape", json={
        "url": "https://zomato.com/",
        "render": {"use_cache": False, "retries": 0, "retry_backoff_ms": 100},
        "formats": ["markdown"],
    })
    assert r.status_code == 502, r.text
    body = r.json()
    assert body["error"] == "RenderError"
    assert body["kind"] == "anti_bot_http2_reset"
    assert "firefox" in body["hint"].lower()
    assert body["url"] == "https://zomato.com/"
    assert "request_id" in body
