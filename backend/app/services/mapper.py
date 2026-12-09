"""
/map service: fast URL discovery.

Sources (in order):
1. /robots.txt  -> Sitemap: entries
2. /sitemap.xml (and nested sitemapindex)
3. shallow HTML scan of homepage links (requests, no JS render for speed)

Returns deduped, optionally filtered list.
"""
from __future__ import annotations
import re
from typing import List, Dict, Set
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup
import tldextract

from ..core.logging_config import get_logger
from ..core.tracing import traced

log = get_logger("svc.mapper")

_HDRS = {"User-Agent": "IlluminatiMapper/1.0 (+https://example.local)"}


def _same_domain(a: str, b: str, include_subdomains: bool) -> bool:
    ea, eb = tldextract.extract(a), tldextract.extract(b)
    if include_subdomains:
        return (ea.domain, ea.suffix) == (eb.domain, eb.suffix)
    return (ea.subdomain, ea.domain, ea.suffix) == (eb.subdomain, eb.domain, eb.suffix)


def _fetch(url: str, client: httpx.Client) -> str:
    try:
        r = client.get(url, headers=_HDRS, timeout=10, follow_redirects=True)
        log.debug("fetch %s -> %s (%d bytes)", url, r.status_code, len(r.text or ""))
        if r.status_code < 400:
            return r.text
    except Exception as e:
        log.warning("fetch failed %s: %s", url, e)
    return ""


def _parse_sitemap(xml: str, client: httpx.Client, depth: int = 0) -> List[str]:
    if depth > 2 or not xml:
        return []
    urls: List[str] = []
    soup = BeautifulSoup(xml, "xml")
    # sitemap index
    for sm in soup.find_all("sitemap"):
        loc = sm.find("loc")
        if loc and loc.text:
            urls.extend(_parse_sitemap(_fetch(loc.text.strip(), client), client, depth + 1))
    for u in soup.find_all("url"):
        loc = u.find("loc")
        if loc and loc.text:
            urls.append(loc.text.strip())
    return urls


@traced("svc.mapper")
def map_site(url: str, include_subdomains: bool = False, limit: int = 500,
             search: str | None = None) -> Dict:
    parsed = urlparse(url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    sources: Dict[str, int] = {"sitemap": 0, "robots": 0, "html": 0}
    found: Set[str] = set()

    with httpx.Client() as client:
        # robots
        robots_txt = _fetch(urljoin(base, "/robots.txt"), client)
        sitemap_urls: List[str] = []
        for line in robots_txt.splitlines():
            if line.lower().startswith("sitemap:"):
                sitemap_urls.append(line.split(":", 1)[1].strip())
                sources["robots"] += 1

        # fallback guesses
        for cand in ["/sitemap.xml", "/sitemap_index.xml", "/sitemap-index.xml"]:
            sitemap_urls.append(urljoin(base, cand))

        for sm in sitemap_urls:
            urls = _parse_sitemap(_fetch(sm, client), client)
            for u in urls:
                if _same_domain(url, u, include_subdomains):
                    if u not in found:
                        sources["sitemap"] += 1
                        found.add(u)

        # homepage shallow link scan
        if len(found) < limit:
            html = _fetch(url, client)
            if html:
                soup = BeautifulSoup(html, "lxml")
                for a in soup.find_all("a", href=True):
                    absu = urljoin(url, a["href"])
                    if absu.startswith("http") and _same_domain(url, absu, include_subdomains):
                        if absu not in found:
                            found.add(absu)
                            sources["html"] += 1
                        if len(found) >= limit:
                            break

    urls = sorted(found)
    if search:
        s = search.lower()
        urls = [u for u in urls if s in u.lower()]
    urls = urls[:limit]
    return {"url": url, "total": len(urls), "urls": urls, "sources": sources}
