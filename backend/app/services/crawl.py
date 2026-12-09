"""
/crawl service: BFS from root URL.

- Respects max_depth, max_pages
- same_domain filter
- include/exclude regex
- optional sitemap seed
- Progress reported via Job row updates

Public: async crawl(db, job_id, params)
"""
from __future__ import annotations
import asyncio
import re
from collections import deque
from datetime import datetime
from typing import Dict, Any, Set
from urllib.parse import urldefrag
import tldextract

from sqlalchemy.orm import Session

from ..models import Job
from . import scrape as scrape_svc
from . import mapper as mapper_svc
from ..core.logging_config import get_logger

log = get_logger("svc.crawl")


def _same_domain(a: str, b: str) -> bool:
    ea, eb = tldextract.extract(a), tldextract.extract(b)
    return (ea.domain, ea.suffix) == (eb.domain, eb.suffix)


def _match_any(patterns, url: str) -> bool:
    return any(re.search(p, url) for p in patterns)


async def crawl(db: Session, job_id: str, params: Dict[str, Any]) -> None:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        return
    try:
        root = params["url"]
        max_depth = int(params.get("max_depth", 2))
        max_pages = int(params.get("max_pages", 25))
        same_domain = bool(params.get("same_domain", True))
        include = params.get("include_patterns") or []
        exclude = params.get("exclude_patterns") or []
        use_sitemap = bool(params.get("use_sitemap", True))
        render_opts = params.get("render") or {}

        job.status = "running"
        job.message = "Seeding queue"
        db.commit()

        seen: Set[str] = set()
        queue = deque([(root, 0)])

        if use_sitemap:
            try:
                m = mapper_svc.map_site(root, include_subdomains=False, limit=max_pages * 2)
                log.info("sitemap seeded %d urls for job=%s", len(m["urls"]), job_id)
                for u in m["urls"][: max_pages * 2]:
                    queue.append((u, 1))
            except Exception as e:
                log.warning("sitemap seed failed job=%s: %s", job_id, e)

        results = []
        while queue and len(results) < max_pages:
            url, depth = queue.popleft()
            url, _ = urldefrag(url)
            if url in seen:
                continue
            seen.add(url)

            if same_domain and not _same_domain(root, url):
                continue
            if include and not _match_any(include, url):
                continue
            if exclude and _match_any(exclude, url):
                continue

            job.message = f"[{len(results)+1}/{max_pages}] {url}"
            job.progress = len(results) / max_pages
            db.commit()

            try:
                data = await scrape_svc.scrape_single(
                    db, url, render_opts,
                    formats=["markdown", "links"],
                    only_main_content=True,
                )
                results.append({
                    "url": data["url"],
                    "title": data["title"],
                    "markdown": data["markdown"],
                    "links_count": len(data["links"]),
                })
                if depth < max_depth:
                    for link in data["links"][:50]:
                        link, _ = urldefrag(link)
                        if link not in seen:
                            queue.append((link, depth + 1))
            except Exception as e:
                log.exception("crawl page failed job=%s url=%s", job_id, url)
                results.append({"url": url, "error": str(e)})

            await asyncio.sleep(0.1)  # breathing room

        job.status = "done"
        job.progress = 1.0
        job.message = f"Crawled {len(results)} pages"
        job.result = {"pages": results, "total": len(results)}
        job.updated_at = datetime.utcnow()
        db.commit()
    except Exception as e:
        log.exception("crawl job=%s FATAL", job_id)
        job.status = "error"
        job.error = str(e)
        db.commit()
