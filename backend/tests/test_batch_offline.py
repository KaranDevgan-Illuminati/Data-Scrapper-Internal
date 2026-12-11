"""
Offline tests for multi-URL batch scraping + CSV/Excel URL parsing.
"""
import asyncio
import io
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.core import renderer as r_mod
from app.core.renderer import RenderError

client = TestClient(app)


def _make_html(title: str, url: str) -> str:
    return f"""
    <html><body>
      <main>
        <h1>{title}</h1>
        <p>Scraped from {url}</p>
        <h2>Details</h2>
        <ul><li>item-a</li><li>item-b</li></ul>
      </main>
    </body></html>
    """


def test_parse_urls_csv_headers_and_headerless():
    csv_bytes = (
        "name,website,notes\n"
        "Alpha,https://example.com/a,ok\n"
        "Beta,https://example.com/b,ok\n"
        "Dup,https://example.com/a,dup\n"
        "Invalid,not-a-url,skip\n"
    ).encode("utf-8")

    r = client.post(
        "/api/batch/parse-urls",
        files={"file": ("sites.csv", csv_bytes, "text/csv")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["url_column"] == "website"
    assert body["label_column"] == "name"
    assert body["valid_count"] == 2
    assert body["skipped_count"] == 1
    assert body["items"][0]["url"] == "https://example.com/a"
    assert body["items"][0]["label"] == "Alpha"
    assert body["items"][1]["url"] == "https://example.com/b"

    # Headerless CSV (first row is already a URL)
    headerless = b"https://example.com/one\nhttps://example.com/two\n"
    r2 = client.post(
        "/api/batch/parse-urls",
        files={"file": ("plain.csv", headerless, "text/csv")},
    )
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["valid_count"] == 2
    assert [i["url"] for i in b2["items"]] == [
        "https://example.com/one",
        "https://example.com/two",
    ]


def test_parse_urls_excel_multisheet():
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame({
            "Label": ["Store 1", "Store 2"],
            "URL": ["https://example.com/s1", "https://example.com/s2"],
        }).to_excel(writer, sheet_name="Stores", index=False)
        pd.DataFrame({
            "title": ["Blog A"],
            "link": ["https://example.com/blog-a"],
        }).to_excel(writer, sheet_name="Blogs", index=False)

    # Default sheet ("Stores")
    r = client.post(
        "/api/batch/parse-urls",
        files={"file": ("targets.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["sheets"] == ["Stores", "Blogs"]
    assert b["selected_sheet"] == "Stores"
    assert [i["url"] for i in b["items"]] == ["https://example.com/s1", "https://example.com/s2"]
    assert b["items"][0]["label"] == "Store 1"

    # Explicit second sheet ("Blogs")
    r2 = client.post(
        "/api/batch/parse-urls",
        files={"file": ("targets.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"sheet_name": "Blogs"},
    )
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["selected_sheet"] == "Blogs"
    assert b2["items"][0]["url"] == "https://example.com/blog-a"
    assert b2["items"][0]["label"] == "Blog A"


def test_batch_concurrent_execution_and_per_url_jobs(monkeypatch):
    state = {"in_flight": 0, "max_in_flight": 0}

    async def concurrent_fake_render(url, opts=None):
        state["in_flight"] += 1
        state["max_in_flight"] = max(state["max_in_flight"], state["in_flight"])
        await asyncio.sleep(0.05)
        state["in_flight"] -= 1
        return {
            "html": _make_html(f"Title for {url}", url),
            "title": f"Title for {url}",
            "final_url": url,
            "links": [f"{url}/sub1", f"{url}/sub2"],
            "screenshot_path": "",
            "status": 200,
            "proxy_used": "",
            "ua_used": "test-ua",
        }

    monkeypatch.setattr(r_mod, "render", concurrent_fake_render)
    client.post("/api/cache/clear")

    r = client.post("/api/batches", json={
        "name": "Concurrent Test Batch",
        "concurrency": 3,
        "render": {"use_cache": False, "engine": "chromium"},
        "items": [
            {"url": "https://example.com/p1", "label": "Page 1"},
            {"url": "https://example.com/p2", "label": "Page 2", "render": {"engine": "firefox", "wait_ms": 250}},
            {"url": "https://example.com/p3", "label": "Page 3"},
        ],
    })
    assert r.status_code == 200, r.text
    created = r.json()
    batch_id = created["batch_id"]
    assert created["total"] == 3
    assert len(created["job_ids"]) == 3

    # Verify concurrent execution actually overlapped
    assert state["max_in_flight"] >= 2

    # Inspect batch status
    b_resp = client.get(f"/api/batches/{batch_id}")
    assert b_resp.status_code == 200, b_resp.text
    batch = b_resp.json()
    assert batch["status"] == "done"
    assert batch["completed"] == 3
    assert batch["failed"] == 0
    assert len(batch["jobs"]) == 3

    # Inspect individual job parameters & full scraped response for URL #2
    job2_id = batch["jobs"][1]["id"]
    j2 = client.get(f"/api/jobs/{job2_id}").json()
    assert j2["batch_id"] == batch_id
    assert j2["status"] == "done"
    assert j2["params"]["url"] == "https://example.com/p2"
    assert j2["params"]["label"] == "Page 2"
    assert j2["params"]["render"]["engine"] == "firefox"
    assert j2["params"]["render"]["wait_ms"] == 250
    assert "Title for https://example.com/p2" in j2["result"]["markdown"]
    assert len(j2["result"]["sections"]) >= 1
    assert len(j2["result"]["links"]) == 2

    # Batch list includes it
    blist = client.get("/api/batches").json()
    assert any(x["id"] == batch_id for x in blist)


def test_batch_partial_failure_and_retry(monkeypatch):
    fail_first = {"should_fail": True}

    async def flaky_render(url, opts=None):
        if "bad" in url and fail_first["should_fail"]:
            raise RenderError("Simulated bot block", {
                "kind": "bot_challenge",
                "hint": "Try engine='firefox'",
                "engine": (opts or {}).get("engine", "chromium"),
                "attempts": 1,
                "url": url,
            })
        return {
            "html": _make_html("Recovered", url),
            "title": "Recovered",
            "final_url": url,
            "links": [],
            "screenshot_path": "",
            "status": 200,
            "proxy_used": "",
            "ua_used": "test-ua",
        }

    monkeypatch.setattr(r_mod, "render", flaky_render)
    client.post("/api/cache/clear")

    r = client.post("/api/batches", json={
        "name": "Partial Batch",
        "concurrency": 2,
        "render": {"use_cache": False},
        "urls": ["https://example.com/good", "https://example.com/bad"],
    })
    assert r.status_code == 200, r.text
    batch_id = r.json()["batch_id"]

    b = client.get(f"/api/batches/{batch_id}").json()
    assert b["status"] == "partial"
    assert b["completed"] == 1
    assert b["failed"] == 1

    bad_job = next(j for j in b["jobs"] if "bad" in j["url"])
    assert bad_job["status"] == "error"
    assert bad_job["error_info"]["kind"] == "bot_challenge"

    # Now fix & retry failed jobs
    fail_first["should_fail"] = False
    r2 = client.post(f"/api/batches/{batch_id}/retry-failed")
    assert r2.status_code == 200, r2.text
    b2 = client.get(f"/api/batches/{batch_id}").json()
    assert b2["status"] == "done"
    assert b2["completed"] == 2
    assert b2["failed"] == 0

    # Also test single-job retry with updated render params
    r3 = client.post(f"/api/jobs/{bad_job['id']}/retry", json={
        "render": {"engine": "firefox", "use_cache": False},
    })
    assert r3.status_code == 200, r3.text
    j_after = client.get(f"/api/jobs/{bad_job['id']}").json()
    assert j_after["status"] == "done"
    assert j_after["params"]["render"]["engine"] == "firefox"
