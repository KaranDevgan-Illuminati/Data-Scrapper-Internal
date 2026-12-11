"""
/scrape service: render URL, clean DOM, build MD + sections, cache.
"""
from __future__ import annotations
from typing import Dict, Any
from sqlalchemy.orm import Session

from ..core import renderer, cleaner, markdown as md_mod, cache as cache_mod
from ..core.logging_config import get_logger
from ..core.tracing import traced

log = get_logger("svc.scrape")


@traced("svc.scrape")
async def scrape_single(
    db: Session,
    url: str,
    render_opts: Dict[str, Any],
    formats: list[str],
    include_tags=None,
    exclude_tags=None,
    only_main_content: bool = True,
) -> Dict[str, Any]:
    use_cache = render_opts.get("use_cache", True)
    ttl = int(render_opts.get("cache_ttl_seconds", 3600))

    cache_opts = {
        "wait_until": render_opts.get("wait_until"),
        "wait_for_selector": render_opts.get("wait_for_selector"),
        "wait_ms": render_opts.get("wait_ms"),
        "user_agent": render_opts.get("user_agent"),
        "only_main_content": only_main_content,
        "include_tags": include_tags,
        "exclude_tags": exclude_tags,
    }
    key = cache_mod.make_key(url, cache_opts)
    cached = cache_mod.get(db, key, ttl) if use_cache else None
    if not cached and use_cache:
        # Release any implicit SQLite read snapshot before async rendering.
        db.rollback()

    if cached:
        log.info("cache hit url=%s key=%s", url, key[:12])
        full_md, sections = md_mod.build_sections(cached.html)
        return {
            "url": cached.url,
            "title": cached.title,
            "markdown": full_md if "markdown" in formats else None,
            "html": cached.html if "html" in formats else None,
            "raw_html": (getattr(cached, "raw_html", "") or "") if "raw_html" in formats else None,
            "links": cached.links if "links" in formats else [],
            "screenshot_url": _ss_to_url(cached.screenshot_path),
            "sections": sections,
            "meta": cached.meta or {},
            "cached": True,
        }

    log.info("cache miss url=%s key=%s -> rendering", url, key[:12])
    rendered = await renderer.render(url, render_opts)
    cleaned_html = cleaner.clean_html(
        rendered["html"],
        include_tags=include_tags,
        exclude_tags=exclude_tags,
        only_main=only_main_content,
    )
    full_md, sections = md_mod.build_sections(cleaned_html)

    cache_mod.put(db, key, rendered["final_url"], {
        "html": cleaned_html,
        "raw_html": rendered["html"],
        "markdown": full_md,
        "title": rendered["title"],
        "screenshot_path": rendered["screenshot_path"],
        "links": rendered["links"],
        "meta": {
            "status": rendered.get("status"),
            "ua_used": rendered.get("ua_used"),
            "proxy_used": rendered.get("proxy_used"),
        },
    })

    return {
        "url": rendered["final_url"],
        "title": rendered["title"],
        "markdown": full_md if "markdown" in formats else None,
        "html": cleaned_html if "html" in formats else None,
        "raw_html": rendered["html"] if "raw_html" in formats else None,
        "links": rendered["links"] if "links" in formats else [],
        "screenshot_url": _ss_to_url(rendered["screenshot_path"]),
        "sections": sections,
        "meta": {
            "status": rendered.get("status"),
            "ua_used": rendered.get("ua_used"),
            "proxy_used": rendered.get("proxy_used"),
        },
        "cached": False,
    }


def _ss_to_url(path: str) -> str | None:
    if not path:
        return None
    import os
    return "/static/screenshots/" + os.path.basename(path)
