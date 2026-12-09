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
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks, Query, Request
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
from .models import Job, CacheEntry
from .schemas import (
    ScrapeRequest, ScrapeResponse, CrawlRequest, MapRequest, MapResponse,
    SearchRequest, JobCreateResponse, JobStatus,
    ExtractionRequest, ExtractionResponse, ExportRequest,
)
from .services import scrape as scrape_svc, crawl as crawl_svc
from .services import mapper as mapper_svc, search as search_svc
from .core import renderer, cache as cache_mod, extractor as extractor_mod
from .core import cleaner as cleaner_mod
from .core.renderer import RenderError
from . import exporters

Base.metadata.create_all(bind=engine)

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

    rows, cols = extractor_mod.run_extraction(
        cleaned_html,
        [s.dict() for s in req.sections],
        [s.dict() for s in req.selectors],
    )
    return {"url": req.url, "rows": rows, "columns": cols}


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
