"""
DOM cleaning + main-content extraction (bottleneck #2: noise/boilerplate strip).

Pipeline:
1. BeautifulSoup parse
2. Remove <script>, <style>, <noscript>, <svg>, <iframe>, <nav>, <footer>,
   <aside>, <form>, cookie-banner/popup heuristics (role=dialog, aria-modal, etc.)
3. Optional include_tags / exclude_tags user overrides
4. If only_main_content: readability.Document picks main body; fallback trafilatura;
   fallback raw <body>.

Public:
- clean_html(raw_html, include_tags=None, exclude_tags=None, only_main=True) -> cleaned_html
- strip_noise(soup)           in-place
- extract_main(raw_html)      -> html snippet of main content
"""
from __future__ import annotations
from typing import Optional, Iterable
from bs4 import BeautifulSoup, Comment

from .logging_config import get_logger
from .tracing import traced

log = get_logger("cleaner")

DEFAULT_DROP_TAGS = {
    "script", "style", "noscript", "svg", "iframe", "nav", "footer",
    "aside", "form", "button", "input", "select", "textarea", "link",
    "meta",
}

POPUP_KEYWORDS = (
    "cookie", "gdpr", "consent", "subscribe", "newsletter", "popup",
    "modal", "overlay", "paywall", "banner", "notification",
)


def strip_noise(soup: BeautifulSoup, extra_drop: Optional[Iterable[str]] = None) -> None:
    drop = set(DEFAULT_DROP_TAGS)
    if extra_drop:
        drop.update(t.lower() for t in extra_drop)
    for tag in soup.find_all(list(drop)):
        tag.decompose()

    # comments
    for c in soup.find_all(string=lambda t: isinstance(t, Comment)):
        c.extract()

    # popup/cookie heuristics
    for el in soup.find_all(True):
        try:
            cls = " ".join(el.get("class") or []).lower()
            idv = (el.get("id") or "").lower()
            role = (el.get("role") or "").lower()
            aria = (el.get("aria-modal") or "").lower()
        except Exception:
            continue
        hay = f"{cls} {idv} {role}"
        if aria == "true" or role in ("dialog", "alertdialog"):
            el.decompose()
            continue
        if any(k in hay for k in POPUP_KEYWORDS):
            el.decompose()


@traced("cleaner")
def extract_main(raw_html: str) -> str:
    """Return HTML snippet of main content. Prefer <main>/<article>, then
    readability, then trafilatura, then <body>."""
    # Fast path: explicit <main>/<article> present
    try:
        soup = BeautifulSoup(raw_html, "lxml")
        for tag in ("main", "article"):
            el = soup.find(tag)
            if el and el.get_text(strip=True):
                return str(el)
    except Exception:
        pass
    try:
        from readability import Document  # readability-lxml
        doc = Document(raw_html)
        summary = doc.summary(html_partial=True)
        if summary and len(summary) > 100:
            return summary
    except Exception:
        pass
    try:
        import trafilatura
        out = trafilatura.extract(
            raw_html, output_format="html", include_links=True, include_tables=True,
            include_images=False, favor_recall=True,
        )
        if out:
            return out
    except Exception:
        pass
    soup = BeautifulSoup(raw_html, "lxml")
    body = soup.body or soup
    return str(body)


def keep_only(soup: BeautifulSoup, include_tags: Iterable[str]) -> None:
    keep = {t.lower() for t in include_tags}
    for tag in soup.find_all(True):
        if tag.name.lower() not in keep:
            tag.unwrap()


@traced("cleaner")
def clean_html(
    raw_html: str,
    include_tags: Optional[Iterable[str]] = None,
    exclude_tags: Optional[Iterable[str]] = None,
    only_main: bool = True,
) -> str:
    """End-to-end DOM clean. Returns cleaned HTML string."""
    if not raw_html:
        log.warning("clean_html got empty input")
        return ""
    before = len(raw_html)
    working = extract_main(raw_html) if only_main else raw_html
    soup = BeautifulSoup(working, "lxml")
    strip_noise(soup, extra_drop=exclude_tags)
    if include_tags:
        keep_only(soup, include_tags)
    out = str(soup)
    log.debug("clean_html %d -> %d chars (only_main=%s)", before, len(out), only_main)
    return out
