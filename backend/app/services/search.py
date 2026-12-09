"""
/search service: web search (DuckDuckGo) + optional scrape of each result.
"""
from __future__ import annotations
import asyncio
from typing import List, Dict, Any
from sqlalchemy.orm import Session

from . import scrape as scrape_svc
from ..core.logging_config import get_logger
from ..core.tracing import traced

log = get_logger("svc.search")


@traced("svc.search")
def ddg_search(query: str, limit: int = 5, region: str = "wt-wt") -> List[Dict[str, str]]:
    from duckduckgo_search import DDGS
    with DDGS() as ddgs:
        raw = list(ddgs.text(query, region=region, max_results=limit)) or []
    out = []
    for r in raw:
        out.append({
            "title": r.get("title") or "",
            "url": r.get("href") or r.get("url") or "",
            "snippet": r.get("body") or "",
        })
    return out


@traced("svc.search")
async def search_and_scrape(
    db: Session, query: str, limit: int, region: str,
    scrape_results: bool, render_opts: Dict[str, Any],
) -> List[Dict[str, Any]]:
    items = ddg_search(query, limit=limit, region=region)
    log.info("DDG %r -> %d hits", query, len(items))
    if not scrape_results:
        return items
    for it in items:
        if not it["url"]:
            continue
        try:
            data = await scrape_svc.scrape_single(
                db, it["url"], render_opts, formats=["markdown"],
                only_main_content=True,
            )
            it["markdown"] = data["markdown"]
        except Exception as e:
            log.exception("search-scrape failed for %s", it["url"])
            it["scrape_error"] = str(e)
    return items
