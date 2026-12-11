"""
Simple SQLite-backed URL cache with TTL.

Key = sha256(url + render_opts_canonical).
Entries store cleaned html, markdown, title, links, screenshot path.
"""
from __future__ import annotations
import hashlib
import json
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..models import CacheEntry
from .logging_config import get_logger

log = get_logger("cache")


def make_key(url: str, opts: Dict[str, Any] | None = None) -> str:
    opts = opts or {}
    # only hash fields that change rendering
    salient = {k: opts.get(k) for k in [
        "wait_until", "wait_for_selector", "wait_ms", "user_agent",
        "only_main_content", "include_tags", "exclude_tags",
    ]}
    blob = url + "|" + json.dumps(salient, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


def get(db: Session, key: str, ttl_seconds: int) -> Optional[CacheEntry]:
    row = db.query(CacheEntry).filter(CacheEntry.url_hash == key).first()
    if not row:
        return None
    if ttl_seconds > 0 and (datetime.utcnow() - row.created_at) > timedelta(seconds=ttl_seconds):
        return None
    return row


def put(db: Session, key: str, url: str, payload: Dict[str, Any]) -> None:
    log.debug("cache put key=%s url=%s html=%d md=%d",
              key[:12], url, len(payload.get("html", "") or ""),
              len(payload.get("markdown", "") or ""))
    row = CacheEntry(
        url_hash=key,
        url=url,
        html=payload.get("html", "") or "",
        raw_html=payload.get("raw_html", "") or "",
        markdown=payload.get("markdown", "") or "",
        title=payload.get("title", "") or "",
        screenshot_path=payload.get("screenshot_path", "") or "",
        links=payload.get("links", []) or [],
        meta=payload.get("meta", {}) or {},
    )
    try:
        db.merge(row)
        db.commit()
    except IntegrityError:
        db.rollback()
        db.merge(row)
        db.commit()
