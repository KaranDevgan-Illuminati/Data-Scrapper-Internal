"""
FastAPI app wiring four Firecrawl-like endpoints + jobs + extraction + export.

Routes:
  GET  /api/health
  POST /api/scrape                 -> sync, single URL
  POST /api/crawl                  -> async, returns job_id
  POST /api/map                    -> sync, URL discovery
  POST /api/search                 -> sync (scrapes inline)
  GET  /api/jobs/{job_id}
  GET  /api/jobs
  POST /api/extract                -> apply picks to cached (or fresh) page
  POST /api/export                 -> stream CSV/JSON/XLSX/MD download
  GET  /static/screenshots/{file}  -> serve screenshots

Also exposes GET /api/cache/clear for dev.
"""
from __future__ import annotations
import os
import uuid
import time
import traceback
import asyncio
from typing import Optional, List

from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks, Query, Request, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy.orm import Session
import io

# ---- logging MUST be configured before everything else ----
from .core.logging_config import setup_logging, request_id_var, get_logger
setup_logging()
log = get_logger("api")

from .database import Base, engine, SessionLocal, get_db
from .models import Batch, Job, CacheEntry
from .schemas import (
    ScrapeRequest, ScrapeResponse, CrawlRequest, MapRequest, MapResponse,
    SearchRequest, JobCreateResponse, JobStatus, JobRetryRequest,
    ExtractionRequest, ExtractionResponse, ExportRequest,
    DetectRequest, DetectResponse,
    BatchCreateRequest, BatchCreateResponse, BatchStatus, ParseUrlsResponse,
)
from .services import scrape as scrape_svc, crawl as crawl_svc, batch as batch_svc
from .services import mapper as mapper_svc, search as search_svc
from .core import renderer, cache as cache_mod, extractor as extractor_mod
from .core import cleaner as cleaner_mod
from .core import detector as detector_mod
from .core.renderer import RenderError
from . import exporters

Base.metadata.create_all(bind=engine)

# Lightweight self-healing migrations on legacy SQLite DBs.
try:
    with engine.begin() as _con:
        _cols = [r[1] for r in _con.exec_driver_sql("PRAGMA table_info(cache)")]
        if _cols and "raw_html" not in _cols:
            _con.exec_driver_sql("ALTER TABLE cache ADD COLUMN raw_html TEXT DEFAULT ''")
            log.info("migrated: added cache.raw_html column")
        _jcols = [r[1] for r in _con.exec_driver_sql("PRAGMA table_info(jobs)")]
        if _jcols and "batch_id" not in _jcols:
            _con.exec_driver_sql("ALTER TABLE jobs ADD COLUMN batch_id VARCHAR(36)")
            log.info("migrated: added jobs.batch_id column")
except Exception as _e:
    log.warning("sqlite migration skipped: %s", _e)

app = FastAPI(
    title="Illuminati Data Scraper",
    description="Firecrawl-like JS-aware scraping toolkit: /scrape /crawl /map /search.",
    version="2.0.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


class RequestContextMiddleware(BaseHTTPMiddleware):
    """
    Attach a request_id (header `X-Request-ID` if provided, else uuid4) to the
    logging contextvar, log access line with duration & status.
    """
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        token = request_id_var.set(rid)
        t0 = time.perf_counter()
        log.info("HTTP %s %s client=%s", request.method, request.url.path,
                 request.client.host if request.client else "?")
        try:
            response = await call_next(request)
        except Exception as e:  # unhandled -> global handler also fires
            dt = (time.perf_counter() - t0) * 1000
            log.exception("HTTP %s %s unhandled %s dur=%.1fms",
                          request.method, request.url.path, type(e).__name__, dt)
            request_id_var.reset(token)
            raise
        dt = (time.perf_counter() - t0) * 1000
        response.headers["X-Request-ID"] = rid
        log.info("HTTP %s %s -> %s dur=%.1fms",
                 request.method, request.url.path, response.status_code, dt)
        request_id_var.reset(token)
        return response


app.add_middleware(RequestContextMiddleware)


@app.exception_handler(HTTPException)
async def http_exc_handler(request: Request, exc: HTTPException):
    log.warning("HTTPException %s on %s: %s", exc.status_code, request.url.path, exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": "HTTPException",
            "status": exc.status_code,
            "detail": exc.detail,
            "path": str(request.url.path),
            "request_id": request_id_var.get(),
        },
        headers={"X-Request-ID": request_id_var.get()},
    )


@app.exception_handler(RenderError)
async def render_err_handler(request: Request, exc: RenderError):
    """Render-specific error: expose classification + actionable hint."""
    log.warning("RenderError on %s kind=%s url=%s: %s",
                request.url.path, exc.info.get("kind"), exc.info.get("url"), exc)
    return JSONResponse(
        status_code=502,
        content={
            "error": "RenderError",
            "status": 502,
            "detail": str(exc),
            "kind": exc.info.get("kind"),
            "hint": exc.info.get("hint"),
            "engine": exc.info.get("engine"),
            "attempts": exc.info.get("attempts"),
            "url": exc.info.get("url"),
            "path": str(request.url.path),
            "request_id": request_id_var.get(),
        },
        headers={"X-Request-ID": request_id_var.get()},
    )


@app.exception_handler(Exception)
async def unhandled_exc_handler(request: Request, exc: Exception):
    tb = traceback.format_exc()
    log.error("Unhandled %s on %s: %s\n%s",
              type(exc).__name__, request.url.path, exc, tb)
    return JSONResponse(
        status_code=500,
        content={
            "error": type(exc).__name__,
            "status": 500,
            "detail": str(exc),
            "path": str(request.url.path),
            "request_id": request_id_var.get(),
            "trace": tb.splitlines()[-15:],   # tail of stack for quick debug
        },
        headers={"X-Request-ID": request_id_var.get()},
    )

SCREENSHOT_DIR = os.environ.get("ILLUMINATI_SCREENSHOT_DIR", "storage/screenshots")
os.makedirs(SCREENSHOT_DIR, exist_ok=True)
app.mount("/static/screenshots", StaticFiles(directory=SCREENSHOT_DIR), name="screenshots")


@app.on_event("shutdown")
async def _close_browser():
    await renderer.shutdown()


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "illuminati-scraper", "version": "2.0.0"}


# --------- /scrape --------- #
@app.post("/api/scrape", response_model=ScrapeResponse)
async def scrape(req: ScrapeRequest, db: Session = Depends(get_db)):
    log.info("scrape url=%s formats=%s only_main=%s", req.url, req.formats, req.only_main_content)
    data = await scrape_svc.scrape_single(
        db, req.url, req.render.dict(),
        formats=req.formats,
        include_tags=req.include_tags,
        exclude_tags=req.exclude_tags,
        only_main_content=req.only_main_content,
    )
    log.info("scrape OK url=%s cached=%s sections=%d links=%d",
             data["url"], data["cached"], len(data["sections"]), len(data["links"]))
    return data


# --------- /crawl (async job) --------- #
def _run_crawl_in_bg(job_id: str, params: dict, rid: str):
    """Background task: own session, own event loop, inherits request_id for traceability."""
    import asyncio as _a
    token = request_id_var.set(rid)
    db = SessionLocal()
    try:
        log.info("crawl job %s starting", job_id)
        _a.run(crawl_svc.crawl(db, job_id, params))
        log.info("crawl job %s finished", job_id)
    except Exception as e:
        log.exception("crawl job %s crashed: %s", job_id, e)
    finally:
        db.close()
        request_id_var.reset(token)


@app.post("/api/crawl", response_model=JobCreateResponse)
def start_crawl(req: CrawlRequest, bg: BackgroundTasks, db: Session = Depends(get_db)):
    job_id = uuid.uuid4().hex
    job = Job(id=job_id, kind="crawl", status="pending", params=req.dict(),
              message="queued")
    db.add(job)
    db.commit()
    bg.add_task(_run_crawl_in_bg, job_id, req.dict(), request_id_var.get())
    log.info("crawl queued job=%s url=%s max_depth=%d max_pages=%d",
             job_id, req.url, req.max_depth, req.max_pages)
    return {"job_id": job_id, "status": "pending"}


@app.get("/api/jobs/{job_id}", response_model=JobStatus)
def get_job(job_id: str, db: Session = Depends(get_db)):
    j = db.query(Job).filter(Job.id == job_id).first()
    if not j:
        raise HTTPException(404, "Job not found")
    return j


@app.get("/api/jobs")
def list_jobs(limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    return db.query(Job).order_by(Job.created_at.desc()).limit(limit).all()


@app.post("/api/jobs/{job_id}/retry", response_model=JobStatus)
def retry_job(
    job_id: str,
    bg: BackgroundTasks,
    req: Optional[JobRetryRequest] = None,
    db: Session = Depends(get_db),
):
    j = db.query(Job).filter(Job.id == job_id).first()
    if not j:
        raise HTTPException(404, "Job not found")
    if j.kind != "scrape":
        raise HTTPException(400, "Only scrape jobs can be retried individually")
    params = dict(j.params or {})
    if req:
        if req.render is not None:
            params["render"] = req.render.dict()
        if req.formats is not None:
            params["formats"] = req.formats
        if req.only_main_content is not None:
            params["only_main_content"] = req.only_main_content
        if req.include_tags is not None:
            params["include_tags"] = req.include_tags
        if req.exclude_tags is not None:
            params["exclude_tags"] = req.exclude_tags
    j.params = params
    j.status = "pending"
    j.progress = 0.0
    j.message = "queued (retry)"
    j.error = ""
    db.commit()
    db.refresh(j)

    def _run_one(jid: str, rid: str):
        import asyncio as _a
        token = request_id_var.set(rid)
        try:
            _a.run(batch_svc.run_single_job_async(jid))
        except Exception as e:
            log.exception("retry job %s crashed: %s", jid, e)
        finally:
            request_id_var.reset(token)

    bg.add_task(_run_one, j.id, request_id_var.get())
    return j


# --------- /batches (multi-URL concurrent scrape + CSV/Excel import) --------- #
def _run_batch_in_bg(batch_id: str, rid: str, only_job_ids: Optional[List[str]] = None):
    import asyncio as _a
    token = request_id_var.set(rid)
    try:
        log.info("batch %s starting (subset=%s)", batch_id, len(only_job_ids) if only_job_ids else "all")
        _a.run(batch_svc.run_batch(batch_id, only_job_ids=only_job_ids))
        log.info("batch %s finished", batch_id)
    except Exception as e:
        log.exception("batch %s crashed: %s", batch_id, e)
    finally:
        request_id_var.reset(token)


@app.post("/api/batch/parse-urls", response_model=ParseUrlsResponse)
async def parse_urls_upload(
    file: UploadFile = File(...),
    url_column: Optional[str] = Form(None),
    label_column: Optional[str] = Form(None),
    sheet_name: Optional[str] = Form(None),
):
    content = await file.read()
    if not content:
        raise HTTPException(400, "Uploaded file is empty")
    try:
        return batch_svc.parse_urls_file(
            file.filename or "upload.csv",
            content,
            url_column=url_column or None,
            label_column=label_column or None,
            sheet_name=sheet_name or None,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/batches", response_model=BatchCreateResponse)
def create_batch(req: BatchCreateRequest, bg: BackgroundTasks, db: Session = Depends(get_db)):
    try:
        batch, jobs = batch_svc.create_batch(db, req.dict())
    except ValueError as e:
        raise HTTPException(400, str(e))
    bg.add_task(_run_batch_in_bg, batch.id, request_id_var.get(), None)
    log.info("batch queued id=%s total=%d concurrency=%d", batch.id, batch.total, batch.concurrency)
    return {
        "batch_id": batch.id,
        "status": batch.status,
        "total": batch.total,
        "job_ids": [j.id for j in jobs],
    }


@app.get("/api/batches")
def list_batches(limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    batches = db.query(Batch).order_by(Batch.created_at.desc()).limit(limit).all()
    out = []
    for b in batches:
        total = b.total or 0
        finished = (b.completed or 0) + (b.failed or 0)
        out.append({
            "id": b.id,
            "name": b.name,
            "status": b.status,
            "concurrency": b.concurrency,
            "total": total,
            "completed": b.completed or 0,
            "failed": b.failed or 0,
            "progress": (finished / total) if total else 0.0,
            "created_at": b.created_at,
            "updated_at": b.updated_at,
        })
    return out


@app.get("/api/batches/{batch_id}", response_model=BatchStatus)
def get_batch(batch_id: str, db: Session = Depends(get_db)):
    b = db.query(Batch).filter(Batch.id == batch_id).first()
    if not b:
        raise HTTPException(404, "Batch not found")
    return batch_svc.build_batch_status(db, b)


@app.post("/api/batches/{batch_id}/cancel", response_model=BatchStatus)
def cancel_batch_endpoint(batch_id: str, db: Session = Depends(get_db)):
    b = batch_svc.cancel_batch(db, batch_id)
    if not b:
        raise HTTPException(404, "Batch not found")
    return batch_svc.build_batch_status(db, b)


@app.post("/api/batches/{batch_id}/retry-failed", response_model=BatchStatus)
def retry_batch_failed(batch_id: str, bg: BackgroundTasks, db: Session = Depends(get_db)):
    b, retry_ids = batch_svc.prepare_retry_failed(db, batch_id)
    if not b:
        raise HTTPException(404, "Batch not found")
    if retry_ids:
        bg.add_task(_run_batch_in_bg, b.id, request_id_var.get(), retry_ids)
    return batch_svc.build_batch_status(db, b)


# --------- /map --------- #
@app.post("/api/map", response_model=MapResponse)
def map_endpoint(req: MapRequest):
    log.info("map url=%s limit=%d subs=%s", req.url, req.limit, req.include_subdomains)
    out = mapper_svc.map_site(
        req.url, include_subdomains=req.include_subdomains,
        limit=req.limit, search=req.search,
    )
    log.info("map OK url=%s total=%d sources=%s", req.url, out["total"], out["sources"])
    return out


# --------- /search --------- #
@app.post("/api/search")
async def search_endpoint(req: SearchRequest, db: Session = Depends(get_db)):
    log.info("search q=%r limit=%d scrape=%s", req.query, req.limit, req.scrape_results)
    items = await search_svc.search_and_scrape(
        db, req.query, req.limit, req.region,
        req.scrape_results, req.render.dict(),
    )
    log.info("search OK q=%r total=%d", req.query, len(items))
    return {"query": req.query, "total": len(items), "items": items}


# --------- /extract --------- #
@app.post("/api/extract", response_model=ExtractionResponse)
async def extract(req: ExtractionRequest, db: Session = Depends(get_db)):
    """
    Apply section + selector picks to a page. Uses cached cleaned HTML if present;
    otherwise renders fresh.
    """
    cache_opts = {
        "wait_until": req.render.wait_until,
        "wait_for_selector": req.render.wait_for_selector,
        "wait_ms": req.render.wait_ms,
        "user_agent": req.render.user_agent,
        "only_main_content": True,
        "include_tags": None,
        "exclude_tags": None,
    }
    key = cache_mod.make_key(req.url, cache_opts)
    entry = cache_mod.get(db, key, req.render.cache_ttl_seconds) if req.use_cache else None

    if entry:
        cleaned_html = entry.html
    else:
        data = await scrape_svc.scrape_single(
            db, req.url, req.render.dict(),
            formats=["html"], only_main_content=True,
        )
        cleaned_html = data["html"] or ""

    raw_html = ""
    if entry and getattr(entry, "raw_html", ""):
        raw_html = entry.raw_html
    else:
        # Re-render to capture raw HTML for JSON-LD / meta picks.
        data = await scrape_svc.scrape_single(
            db, req.url, req.render.dict(),
            formats=["html", "raw_html"], only_main_content=True,
        )
        cleaned_html = data["html"] or cleaned_html
        raw_html = data.get("raw_html") or ""
        if not raw_html:
            # fetch raw_html straight from freshly cached row
            fresh = cache_mod.get(db, key, req.render.cache_ttl_seconds)
            if fresh:
                raw_html = getattr(fresh, "raw_html", "") or ""

    rows, cols = extractor_mod.run_extraction(
        cleaned_html,
        [s.dict() for s in req.sections],
        [s.dict() for s in req.selectors],
        raw_html=raw_html,
    )
    return {"url": req.url, "rows": rows, "columns": cols}


# --------- /detect (auto field discovery) --------- #
@app.post("/api/detect", response_model=DetectResponse)
async def detect(req: DetectRequest, db: Session = Depends(get_db)):
    """
    Render URL (or use cache) then auto-discover candidate fields
    (JSON-LD, meta, microdata, repeated card groups, heuristic class hints).
    """
    log.info("detect url=%s", req.url)
    data = await scrape_svc.scrape_single(
        db, req.url, req.render.dict(),
        formats=["html", "raw_html"], only_main_content=True,
    )
    cleaned_html = data["html"] or ""
    raw_html = data.get("raw_html") or ""
    if not raw_html:
        # cache hit path: pull raw from cache row
        cache_opts = {
            "wait_until": req.render.wait_until,
            "wait_for_selector": req.render.wait_for_selector,
            "wait_ms": req.render.wait_ms,
            "user_agent": req.render.user_agent,
            "only_main_content": True,
            "include_tags": None,
            "exclude_tags": None,
        }
        key = cache_mod.make_key(req.url, cache_opts)
        entry = cache_mod.get(db, key, req.render.cache_ttl_seconds)
        if entry:
            raw_html = getattr(entry, "raw_html", "") or ""
    result = detector_mod.detect_fields(raw_html, cleaned_html)
    log.info("detect OK url=%s candidates=%d", req.url, len(result["candidates"]))
    return {"url": data["url"], "candidates": result["candidates"]}


# --------- /export --------- #
@app.post("/api/export")
def export(req: ExportRequest):
    data, media, ext = exporters.export(req.format, req.rows, req.columns)
    filename = (req.filename or "illuminati_export") + "." + ext
    return StreamingResponse(
        io.BytesIO(data),
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# --------- dev utils --------- #
@app.post("/api/cache/clear")
def clear_cache(db: Session = Depends(get_db)):
    n = db.query(CacheEntry).delete()
    db.commit()
    return {"cleared": n}
