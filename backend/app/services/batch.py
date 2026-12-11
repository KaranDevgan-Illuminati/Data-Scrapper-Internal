"""
Multi-URL batch scraping service & CSV/Excel URL parser.

- parse_urls_file: extracts URLs (+ optional labels) from .csv, .xlsx, .xls, .txt
- create_batch: persists Batch + N child Job rows (kind="scrape")
- run_batch: executes pending/running jobs concurrently using asyncio.Semaphore
- retry_batch_jobs / retry_single_job / cancel_batch / build_batch_status
"""
from __future__ import annotations
import asyncio
import io
import os
import re
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import pandas as pd
from sqlalchemy.orm import Session

from ..core import renderer
from ..core.logging_config import get_logger
from ..core.renderer import RenderError
from ..database import SessionLocal
from ..models import Batch, Job
from . import scrape as scrape_svc

log = get_logger("svc.batch")

_URL_RE = re.compile(r"https?://[^\s,;\"'<>]+", re.IGNORECASE)
_URL_COL_HINTS = (
    "url", "urls", "link", "links", "website", "websites",
    "site", "page", "uri", "href", "target", "domain",
)
_LABEL_COL_HINTS = (
    "label", "name", "title", "restaurant", "company",
    "business", "store", "outlet", "description", "notes",
)


def normalize_url(raw: str) -> Optional[str]:
    """Normalize and validate a candidate URL string. Returns None if invalid."""
    if not raw:
        return None
    s = str(raw).strip().strip('"').strip("'")
    if not s or s.lower() in ("nan", "none", "null", "n/a", "-"):
        return None
    if s.startswith("www."):
        s = "https://" + s
    parsed = urlparse(s)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None
    return s


def _looks_like_url(val: Any) -> bool:
    return normalize_url(str(val)) is not None


def _df_from_csv(content: bytes) -> pd.DataFrame:
    last_err: Optional[Exception] = None
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            df = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, encoding=enc)
            # If any header cell is itself a URL, treat the file as headerless.
            if any(_looks_like_url(c) for c in df.columns):
                df = pd.read_csv(
                    io.BytesIO(content), dtype=str, keep_default_na=False,
                    encoding=enc, header=None,
                )
                df.columns = [f"col_{i + 1}" for i in range(len(df.columns))]
            return df
        except Exception as e:
            last_err = e
    raise ValueError(f"Could not parse CSV file: {last_err}")


def _df_from_excel(
    content: bytes, sheet_name: Optional[str] = None
) -> Tuple[pd.DataFrame, List[str], str]:
    try:
        xl = pd.ExcelFile(io.BytesIO(content))
    except Exception as e:
        raise ValueError(f"Could not parse Excel workbook: {e}") from e

    sheets = [str(s) for s in xl.sheet_names]
    if not sheets:
        raise ValueError("Excel workbook has no sheets")

    chosen = sheet_name if sheet_name in sheets else sheets[0]
    df = xl.parse(chosen, dtype=str, keep_default_na=False)
    if any(_looks_like_url(c) for c in df.columns):
        df = xl.parse(chosen, dtype=str, keep_default_na=False, header=None)
        df.columns = [f"col_{i + 1}" for i in range(len(df.columns))]
    return df, sheets, chosen


def _pick_url_column(df: pd.DataFrame, requested: Optional[str] = None) -> Optional[str]:
    cols = [str(c) for c in df.columns]
    if requested and requested in cols:
        return requested

    for hint in _URL_COL_HINTS:
        for c in cols:
            if c.strip().lower() == hint or hint in c.strip().lower().split("_"):
                if any(_looks_like_url(v) for v in df[c].tolist()):
                    return c

    best_col = None
    best_hits = 0
    for c in cols:
        hits = sum(1 for v in df[c].tolist() if _looks_like_url(v))
        if hits > best_hits:
            best_hits = hits
            best_col = c
    return best_col


def _pick_label_column(
    df: pd.DataFrame, url_col: Optional[str], requested: Optional[str] = None
) -> Optional[str]:
    cols = [str(c) for c in df.columns]
    if requested and requested in cols and requested != url_col:
        return requested
    for hint in _LABEL_COL_HINTS:
        for c in cols:
            if c == url_col:
                continue
            cl = c.strip().lower()
            if cl == hint or hint in cl:
                return c
    return None


def parse_urls_file(
    filename: str,
    content: bytes,
    url_column: Optional[str] = None,
    label_column: Optional[str] = None,
    sheet_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Parse URLs from an uploaded CSV, Excel (.xlsx/.xls), or text file.
    Returns columns, sheets, detected url_column/label_column, and extracted items.
    """
    ext = os.path.splitext(filename or "")[1].lower()

    if ext in (".txt", ".urls", ""):
        text = content.decode("utf-8-sig", errors="replace")
        raw_tokens = re.split(r"[\r\n,;]+", text)
        items: List[Dict[str, Any]] = []
        seen = set()
        skipped = 0
        total_rows = 0
        for idx, tok in enumerate(raw_tokens):
            tok = tok.strip()
            if not tok:
                continue
            total_rows += 1
            norm = normalize_url(tok)
            if not norm:
                skipped += 1
                continue
            if norm not in seen:
                seen.add(norm)
                items.append({"url": norm, "label": None, "row_index": idx + 1})
        return {
            "filename": filename,
            "sheets": [],
            "selected_sheet": None,
            "columns": ["url"],
            "url_column": "url",
            "label_column": None,
            "items": items,
            "total_rows": total_rows,
            "valid_count": len(items),
            "skipped_count": skipped,
        }

    sheets: List[str] = []
    selected_sheet: Optional[str] = None

    if ext in (".xlsx", ".xls", ".xlsm"):
        df, sheets, selected_sheet = _df_from_excel(content, sheet_name=sheet_name)
    elif ext in (".csv", ".tsv"):
        if ext == ".tsv":
            df = pd.read_csv(io.BytesIO(content), sep="\t", dtype=str, keep_default_na=False)
        else:
            df = _df_from_csv(content)
    else:
        raise ValueError(f"Unsupported file format {ext!r}. Use .csv, .xlsx, .xls, or .txt")

    df.columns = [str(c) for c in df.columns]
    columns = list(df.columns)
    chosen_url_col = _pick_url_column(df, requested=url_column)
    chosen_label_col = _pick_label_column(df, chosen_url_col, requested=label_column)

    items = []
    seen = set()
    skipped = 0
    total_rows = len(df)

    for idx, row in df.iterrows():
        raw_val = row.get(chosen_url_col, "") if chosen_url_col else ""
        norm = normalize_url(raw_val)
        if not norm:
            # Fallback: scan other cells in the row for an http(s) URL if no column matched
            if not chosen_url_col:
                for c in columns:
                    m = _URL_RE.search(str(row.get(c, "")))
                    if m:
                        norm = normalize_url(m.group(0))
                        if norm:
                            break
        if not norm:
            skipped += 1
            continue
        if norm in seen:
            continue
        seen.add(norm)
        lbl = None
        if chosen_label_col:
            raw_lbl = str(row.get(chosen_label_col, "")).strip()
            if raw_lbl and raw_lbl.lower() not in ("nan", "none"):
                lbl = raw_lbl
        items.append({"url": norm, "label": lbl, "row_index": int(idx) + 1})

    return {
        "filename": filename,
        "sheets": sheets,
        "selected_sheet": selected_sheet,
        "columns": columns,
        "url_column": chosen_url_col,
        "label_column": chosen_label_col,
        "items": items,
        "total_rows": total_rows,
        "valid_count": len(items),
        "skipped_count": skipped,
    }


def _merge_item_params(req_dict: Dict[str, Any], item: Dict[str, Any]) -> Dict[str, Any]:
    """Merge batch-level scrape/render defaults with any per-URL overrides."""
    base_render = dict(req_dict.get("render") or {})
    item_render = item.get("render") or {}
    merged_render = {**base_render, **{k: v for k, v in item_render.items() if v is not None}}

    return {
        "url": item["url"],
        "label": item.get("label"),
        "render": merged_render,
        "formats": item.get("formats") or req_dict.get("formats") or ["markdown", "html", "links"],
        "include_tags": item.get("include_tags") if item.get("include_tags") is not None else req_dict.get("include_tags"),
        "exclude_tags": item.get("exclude_tags") if item.get("exclude_tags") is not None else req_dict.get("exclude_tags"),
        "only_main_content": (
            item["only_main_content"]
            if item.get("only_main_content") is not None
            else bool(req_dict.get("only_main_content", True))
        ),
    }


def create_batch(db: Session, req_dict: Dict[str, Any]) -> Tuple[Batch, List[Job]]:
    """Create a Batch row + one Job(kind='scrape') row per URL."""
    raw_items = list(req_dict.get("items") or [])
    if not raw_items and req_dict.get("urls"):
        raw_items = [{"url": u} for u in req_dict["urls"]]

    clean_items: List[Dict[str, Any]] = []
    seen = set()
    for it in raw_items:
        norm = normalize_url(it.get("url", ""))
        if not norm or norm in seen:
            continue
        seen.add(norm)
        clean_items.append({**it, "url": norm})

    if not clean_items:
        raise ValueError("At least one valid http(s) URL is required")
    if len(clean_items) > 500:
        raise ValueError("Batch limit is 500 URLs per run")

    batch_id = uuid.uuid4().hex
    name = (req_dict.get("name") or "").strip() or f"Batch ({len(clean_items)} URLs)"
    concurrency = max(1, min(10, int(req_dict.get("concurrency", 3))))

    shared_params = {
        "render": req_dict.get("render") or {},
        "formats": req_dict.get("formats") or ["markdown", "html", "links"],
        "include_tags": req_dict.get("include_tags"),
        "exclude_tags": req_dict.get("exclude_tags"),
        "only_main_content": bool(req_dict.get("only_main_content", True)),
    }

    batch = Batch(
        id=batch_id,
        name=name,
        status="pending",
        concurrency=concurrency,
        total=len(clean_items),
        completed=0,
        failed=0,
        params=shared_params,
    )
    db.add(batch)

    jobs: List[Job] = []
    for it in clean_items:
        job_params = _merge_item_params(req_dict, it)
        job_params["batch_id"] = batch_id
        job = Job(
            id=uuid.uuid4().hex,
            batch_id=batch_id,
            kind="scrape",
            status="pending",
            params=job_params,
            progress=0.0,
            message="queued",
            result={},
            error="",
        )
        db.add(job)
        jobs.append(job)

    db.commit()
    return batch, jobs


def _summarize_job(job: Job) -> Dict[str, Any]:
    params = job.params or {}
    result = job.result or {}
    meta = result.get("meta") or {}
    return {
        "id": job.id,
        "url": params.get("url") or result.get("url") or "",
        "label": params.get("label"),
        "status": job.status,
        "progress": float(job.progress or 0.0),
        "message": job.message or "",
        "error": job.error or "",
        "params": params,
        "title": result.get("title") or "",
        "cached": bool(result.get("cached", False)),
        "duration_ms": meta.get("duration_ms"),
        "sections_count": len(result.get("sections") or []),
        "links_count": len(result.get("links") or []),
        "markdown_len": len(result.get("markdown") or ""),
        "has_screenshot": bool(result.get("screenshot_url")),
        "error_info": result.get("error_info"),
        "created_at": job.created_at,
        "updated_at": job.updated_at,
    }


def _recompute_batch_counts(db: Session, batch: Batch, jobs: List[Job]) -> None:
    done_n = sum(1 for j in jobs if j.status == "done")
    err_n = sum(1 for j in jobs if j.status == "error")
    cancelled_n = sum(1 for j in jobs if j.status == "cancelled")
    running_n = sum(1 for j in jobs if j.status == "running")
    pending_n = sum(1 for j in jobs if j.status == "pending")

    batch.total = len(jobs)
    batch.completed = done_n
    batch.failed = err_n

    if running_n > 0 or pending_n > 0:
        batch.status = "running" if (running_n > 0 or done_n > 0 or err_n > 0) else "pending"
    else:
        if cancelled_n == len(jobs) or (cancelled_n > 0 and done_n == 0 and err_n == 0):
            batch.status = "cancelled"
        elif err_n == 0 and cancelled_n == 0:
            batch.status = "done"
        elif done_n > 0:
            batch.status = "partial"
        else:
            batch.status = "error"
    batch.updated_at = datetime.utcnow()


def build_batch_status(db: Session, batch: Batch) -> Dict[str, Any]:
    jobs = (
        db.query(Job)
        .filter(Job.batch_id == batch.id)
        .order_by(Job.created_at.asc(), Job.id.asc())
        .all()
    )
    done_n = sum(1 for j in jobs if j.status == "done")
    err_n = sum(1 for j in jobs if j.status == "error")
    running_n = sum(1 for j in jobs if j.status == "running")
    pending_n = sum(1 for j in jobs if j.status == "pending")
    cancelled_n = sum(1 for j in jobs if j.status == "cancelled")
    total = len(jobs)
    finished = done_n + err_n + cancelled_n
    progress = (finished / total) if total else 0.0

    return {
        "id": batch.id,
        "name": batch.name,
        "status": batch.status,
        "concurrency": batch.concurrency,
        "total": total,
        "completed": done_n,
        "failed": err_n,
        "running": running_n,
        "pending": pending_n,
        "progress": progress,
        "params": batch.params or {},
        "jobs": [_summarize_job(j) for j in jobs],
        "created_at": batch.created_at,
        "updated_at": batch.updated_at,
    }


async def _execute_single_job(job_id: str, db_lock: asyncio.Lock) -> None:
    """Execute one scrape job safely using isolated short-lived DB sessions."""
    async with db_lock:
        db = SessionLocal()
        try:
            job = db.query(Job).filter(Job.id == job_id).first()
            if not job or job.status == "cancelled":
                return
            if job.batch_id:
                b = db.query(Batch).filter(Batch.id == job.batch_id).first()
                if b and b.status == "cancelled":
                    job.status = "cancelled"
                    job.message = "cancelled"
                    job.updated_at = datetime.utcnow()
                    db.commit()
                    return
            params = dict(job.params or {})
            job.status = "running"
            job.progress = 0.2
            job.message = f"Scraping {params.get('url', '')}"
            job.error = ""
            job.updated_at = datetime.utcnow()
            db.commit()
        finally:
            db.close()

    url = params["url"]
    t0 = time.perf_counter()
    worker_db = SessionLocal()
    try:
        data = await scrape_svc.scrape_single(
            worker_db,
            url,
            params.get("render") or {},
            formats=params.get("formats") or ["markdown", "html", "links"],
            include_tags=params.get("include_tags"),
            exclude_tags=params.get("exclude_tags"),
            only_main_content=bool(params.get("only_main_content", True)),
        )
        dur_ms = int((time.perf_counter() - t0) * 1000)
        meta = dict(data.get("meta") or {})
        meta["duration_ms"] = dur_ms
        data["meta"] = meta

        async with db_lock:
            db = SessionLocal()
            try:
                job = db.query(Job).filter(Job.id == job_id).first()
                if job:
                    job.status = "done"
                    job.progress = 1.0
                    job.message = f"done ({dur_ms}ms){' · cached' if data.get('cached') else ''}"
                    job.result = data
                    job.error = ""
                    job.updated_at = datetime.utcnow()
                    if job.batch_id:
                        b = db.query(Batch).filter(Batch.id == job.batch_id).first()
                        if b:
                            jobs = db.query(Job).filter(Job.batch_id == b.id).all()
                            _recompute_batch_counts(db, b, jobs)
                    db.commit()
            finally:
                db.close()
    except RenderError as re_err:
        dur_ms = int((time.perf_counter() - t0) * 1000)
        log.warning("batch job=%s RenderError url=%s: %s", job_id, url, re_err)
        async with db_lock:
            db = SessionLocal()
            try:
                job = db.query(Job).filter(Job.id == job_id).first()
                if job:
                    job.status = "error"
                    job.progress = 1.0
                    job.message = re_err.info.get("kind") or "render_error"
                    job.error = str(re_err)
                    job.result = {
                        "url": url,
                        "error_info": re_err.info,
                        "meta": {"duration_ms": dur_ms},
                    }
                    job.updated_at = datetime.utcnow()
                    if job.batch_id:
                        b = db.query(Batch).filter(Batch.id == job.batch_id).first()
                        if b:
                            jobs = db.query(Job).filter(Job.batch_id == b.id).all()
                            _recompute_batch_counts(db, b, jobs)
                    db.commit()
            finally:
                db.close()
    except Exception as exc:
        dur_ms = int((time.perf_counter() - t0) * 1000)
        log.exception("batch job=%s failed url=%s", job_id, url)
        async with db_lock:
            db = SessionLocal()
            try:
                job = db.query(Job).filter(Job.id == job_id).first()
                if job:
                    job.status = "error"
                    job.progress = 1.0
                    job.message = type(exc).__name__
                    job.error = str(exc)
                    job.result = {"url": url, "meta": {"duration_ms": dur_ms}}
                    job.updated_at = datetime.utcnow()
                    if job.batch_id:
                        b = db.query(Batch).filter(Batch.id == job.batch_id).first()
                        if b:
                            jobs = db.query(Job).filter(Job.batch_id == b.id).all()
                            _recompute_batch_counts(db, b, jobs)
                    db.commit()
            finally:
                db.close()
    finally:
        worker_db.close()


async def run_batch(batch_id: str, only_job_ids: Optional[List[str]] = None) -> None:
    """Run all pending jobs in a batch concurrently up to batch.concurrency."""
    db_lock = asyncio.Lock()
    db = SessionLocal()
    try:
        batch = db.query(Batch).filter(Batch.id == batch_id).first()
        if not batch:
            return
        q = db.query(Job).filter(Job.batch_id == batch_id, Job.status == "pending")
        if only_job_ids is not None:
            q = q.filter(Job.id.in_(only_job_ids))
        job_ids = [j.id for j in q.order_by(Job.created_at.asc(), Job.id.asc()).all()]
        concurrency = max(1, min(10, int(batch.concurrency or 3)))
        if job_ids:
            batch.status = "running"
            batch.updated_at = datetime.utcnow()
            db.commit()
    finally:
        db.close()

    if not job_ids:
        return

    sem = asyncio.Semaphore(concurrency)

    async def _bounded(jid: str) -> None:
        async with sem:
            await _execute_single_job(jid, db_lock)

    try:
        await asyncio.gather(*(_bounded(jid) for jid in job_ids))
    finally:
        async with db_lock:
            db = SessionLocal()
            try:
                batch = db.query(Batch).filter(Batch.id == batch_id).first()
                if batch:
                    jobs = db.query(Job).filter(Job.batch_id == batch_id).all()
                    _recompute_batch_counts(db, batch, jobs)
                    db.commit()
            finally:
                db.close()
        await renderer.shutdown_current_loop()


async def run_single_job_async(job_id: str) -> None:
    """Execute one retried scrape job and close its loop's Playwright runtime."""
    db_lock = asyncio.Lock()
    try:
        await _execute_single_job(job_id, db_lock)
    finally:
        await renderer.shutdown_current_loop()


def cancel_batch(db: Session, batch_id: str) -> Optional[Batch]:
    batch = db.query(Batch).filter(Batch.id == batch_id).first()
    if not batch:
        return None
    jobs = db.query(Job).filter(Job.batch_id == batch_id).all()
    for j in jobs:
        if j.status == "pending":
            j.status = "cancelled"
            j.message = "cancelled"
            j.updated_at = datetime.utcnow()
    batch.status = "cancelled"
    batch.updated_at = datetime.utcnow()
    _recompute_batch_counts(db, batch, jobs)
    db.commit()
    return batch


def prepare_retry_failed(db: Session, batch_id: str) -> Tuple[Optional[Batch], List[str]]:
    batch = db.query(Batch).filter(Batch.id == batch_id).first()
    if not batch:
        return None, []
    jobs = db.query(Job).filter(Job.batch_id == batch_id).all()
    retry_ids: List[str] = []
    for j in jobs:
        if j.status in ("error", "cancelled"):
            j.status = "pending"
            j.progress = 0.0
            j.message = "queued (retry)"
            j.error = ""
            j.updated_at = datetime.utcnow()
            retry_ids.append(j.id)
    if retry_ids:
        batch.status = "running"
        batch.updated_at = datetime.utcnow()
        _recompute_batch_counts(db, batch, jobs)
        db.commit()
    return batch, retry_ids
