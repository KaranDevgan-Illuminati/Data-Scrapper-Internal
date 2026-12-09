"""
API-level tests that DO NOT hit the network.
Uses TestClient + monkeypatches renderer.render + DDG.
"""
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.services import scrape as scrape_svc
from app.services import search as search_svc

client = TestClient(app)


FAKE_HTML = """
<html><body>
  <nav>menu</nav>
  <main>
    <h1>Hello World</h1>
    <p>para</p>
    <h2>Items</h2>
    <ul><li>one</li><li>two</li></ul>
  </main>
  <footer>f</footer>
</body></html>
"""


async def fake_render(url, opts=None):
    return {
        "html": FAKE_HTML, "title": "Hello World", "final_url": url,
        "links": ["https://example.com/a", "https://example.com/b"],
        "screenshot_path": "", "status": 200, "proxy_used": "", "ua_used": "test-ua",
    }


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_scrape_with_fake_renderer(monkeypatch):
    from app.core import renderer as r_mod
    monkeypatch.setattr(r_mod, "render", fake_render)
    # clear cache first
    client.post("/api/cache/clear")
    r = client.post("/api/scrape", json={
        "url": "https://example.com/x",
        "render": {"use_cache": False, "screenshot": False},
        "formats": ["markdown", "html", "links"],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert "# Hello World" in body["markdown"]
    assert any(s["heading"] == "Items" for s in body["sections"])
    assert len(body["links"]) == 2


def test_extract_endpoint(monkeypatch):
    from app.core import renderer as r_mod
    monkeypatch.setattr(r_mod, "render", fake_render)
    client.post("/api/cache/clear")
    # scrape first to populate sections
    s = client.post("/api/scrape", json={
        "url": "https://example.com/y",
        "render": {"use_cache": True},
        "formats": ["html"],
    }).json()
    items_section = next(x for x in s["sections"] if x["heading"] == "Items")
    r = client.post("/api/extract", json={
        "url": "https://example.com/y",
        "use_cache": True,
        "sections": [{"id": items_section["id"], "label": "items_md"}],
        "selectors": [{"css": "li", "label": "items", "multi": True}],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["rows"][0]["items"] == "one"
    assert len(body["rows"]) == 2
    assert "items_md" in body["columns"]


def test_export_csv():
    r = client.post("/api/export", json={
        "rows": [{"a": 1}, {"a": 2}], "format": "csv",
    })
    assert r.status_code == 200
    assert b"a" in r.content and b"1" in r.content


def test_search_endpoint(monkeypatch):
    monkeypatch.setattr(search_svc, "ddg_search",
        lambda q, limit=5, region="wt-wt": [
            {"title": "T1", "url": "https://example.com/1", "snippet": "s1"},
        ])
    from app.core import renderer as r_mod
    monkeypatch.setattr(r_mod, "render", fake_render)
    client.post("/api/cache/clear")
    r = client.post("/api/search", json={
        "query": "pizza reviews", "limit": 1,
        "scrape_results": True,
        "render": {"use_cache": False},
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 1
    assert "# Hello World" in body["items"][0]["markdown"]


def test_map_endpoint(monkeypatch):
    # stub httpx.Client used in mapper
    from app.services import mapper as m
    class FakeResp:
        def __init__(self, text, code=200):
            self.text, self.status_code = text, code
    class FakeClient:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def get(self, url, **kw):
            if url.endswith("robots.txt"):
                return FakeResp("Sitemap: https://ex.com/sitemap.xml")
            if url.endswith("sitemap.xml"):
                return FakeResp(
                    '<?xml version="1.0"?><urlset>'
                    '<url><loc>https://ex.com/a</loc></url>'
                    '<url><loc>https://ex.com/b</loc></url>'
                    '</urlset>')
            if url == "https://ex.com/":
                return FakeResp('<html><a href="/c">c</a></html>')
            return FakeResp("", 404)
    monkeypatch.setattr(m.httpx, "Client", FakeClient)
    r = client.post("/api/map", json={"url": "https://ex.com/", "limit": 50})
    assert r.status_code == 200
    body = r.json()
    assert "https://ex.com/a" in body["urls"]
    assert "https://ex.com/b" in body["urls"]


def test_crawl_job_lifecycle(monkeypatch):
    from app.core import renderer as r_mod
    monkeypatch.setattr(r_mod, "render", fake_render)
    # disable sitemap seed to keep deterministic
    r = client.post("/api/crawl", json={
        "url": "https://example.com/",
        "max_depth": 1, "max_pages": 2,
        "use_sitemap": False,
        "render": {"use_cache": False},
    })
    assert r.status_code == 200
    job_id = r.json()["job_id"]
    # poll
    import time
    for _ in range(50):
        js = client.get(f"/api/jobs/{job_id}").json()
        if js["status"] in ("done", "error"):
            break
        time.sleep(0.2)
    assert js["status"] == "done", js
    assert js["result"]["total"] >= 1
