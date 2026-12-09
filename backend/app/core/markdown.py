"""
HTML -> Markdown + section tagging (bottleneck #3: LLM-ready formatting).

- html_to_markdown(html) -> str
- build_sections(cleaned_html) -> (markdown, sections[])
  sections: [{id, level, heading, anchor, md}]  built by splitting on headings.

Sections power the UI's "pick what you want" checkboxes.
"""
from __future__ import annotations
import re
import hashlib
from typing import List, Dict, Tuple
from bs4 import BeautifulSoup
from markdownify import markdownify as md

from .logging_config import get_logger
from .tracing import traced

log = get_logger("markdown")


def html_to_markdown(html: str) -> str:
    if not html:
        return ""
    out = md(html, heading_style="ATX", bullets="-", strip=["img"])
    # collapse 3+ blank lines
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out


def _slug(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    s = re.sub(r"\s+", "-", s)
    return s[:60] or "section"


def _effective_root(soup: BeautifulSoup):
    """Descend through wrapper-only elements until we hit the real content layer."""
    node = soup.body or soup
    for _ in range(6):
        kids = [c for c in node.children if getattr(c, "name", None)]
        if len(kids) == 1 and kids[0].name in ("div", "section", "main", "article"):
            node = kids[0]
            continue
        break
    return node


@traced("markdown")
def build_sections(cleaned_html: str) -> Tuple[str, List[Dict]]:
    """
    Split cleaned HTML by H1-H6 into sections. Each section becomes a chunk of MD
    plus a stable id (short sha). The full MD is also returned.
    """
    if not cleaned_html:
        return "", []

    soup = BeautifulSoup(cleaned_html, "lxml")
    root = _effective_root(soup)
    children = [c for c in root.children if getattr(c, "name", None)]

    sections: List[Dict] = []
    current = {"level": 0, "heading": "Introduction", "anchor": "intro", "nodes": []}

    def flush():
        if not current["nodes"]:
            return
        snippet_html = "".join(str(n) for n in current["nodes"])
        snippet_md = html_to_markdown(snippet_html)
        if not snippet_md.strip() and current["level"] == 0:
            return
        sid = hashlib.sha1(
            f"{current['heading']}|{snippet_md[:120]}".encode()
        ).hexdigest()[:10]
        sections.append({
            "id": sid,
            "level": current["level"],
            "heading": current["heading"],
            "anchor": current["anchor"],
            "md": snippet_md,
        })

    for el in children:
        name = (el.name or "").lower()
        m = re.match(r"^h([1-6])$", name)
        if m:
            flush()
            lvl = int(m.group(1))
            heading = el.get_text(" ", strip=True) or f"Section {len(sections)+1}"
            current = {
                "level": lvl,
                "heading": heading,
                "anchor": _slug(heading),
                "nodes": [el],
            }
        else:
            current["nodes"].append(el)
    flush()

    full_md = html_to_markdown(str(root))
    log.debug("built %d sections, md=%d chars", len(sections), len(full_md))
    return full_md, sections
