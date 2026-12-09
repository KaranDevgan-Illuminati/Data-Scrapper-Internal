"""
OPTIONAL live tests. Require:
  - playwright browsers installed: `playwright install chromium`
  - network access
Run with:
  RUN_LIVE=1 pytest backend/tests/test_live_scrape.py -s
"""
import os
import pytest

LIVE = os.environ.get("RUN_LIVE") == "1"
pytestmark = pytest.mark.skipif(not LIVE, reason="Set RUN_LIVE=1 to run live network tests")


def test_scrape_example_com():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    r = c.post("/api/scrape", json={
        "url": "https://example.com",
        "render": {"use_cache": False, "screenshot": False, "wait_until": "domcontentloaded"},
        "formats": ["markdown", "links"],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert "Example Domain" in (body["markdown"] or "") or "Example" in body["title"]


def test_map_example_com():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    r = c.post("/api/map", json={"url": "https://example.com", "limit": 10})
    assert r.status_code == 200
