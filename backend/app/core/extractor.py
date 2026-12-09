"""
User-driven extraction:
- section picks (by section id from /scrape output)
- CSS selector picks (optionally attribute, optionally multi)

Both operate on the *cleaned* HTML (so boilerplate already gone).
"""
from __future__ import annotations
from typing import Dict, Any, List, Tuple
from bs4 import BeautifulSoup

from .markdown import build_sections
from .logging_config import get_logger
from .tracing import traced

log = get_logger("extractor")


def extract_sections(cleaned_html: str, section_picks: List[Dict[str, Any]]) -> Dict[str, str]:
    """Return {label_or_heading: md_snippet} for picked sections."""
    _, sections = build_sections(cleaned_html)
    by_id = {s["id"]: s for s in sections}
    out: Dict[str, str] = {}
    for p in section_picks:
        sec = by_id.get(p["id"])
        if not sec:
            continue
        label = p.get("label") or sec["heading"]
        out[label] = sec["md"]
    return out


@traced("extractor")
def extract_selectors(cleaned_html: str, selector_picks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    For each selector pick returns {label: value|list}.
    If multi=True -> list of texts/attrs; else first match.
    """
    soup = BeautifulSoup(cleaned_html, "lxml")
    out: Dict[str, Any] = {}
    for p in selector_picks:
        css = p.get("css", "").strip()
        label = p.get("label") or css or "field"
        attr = p.get("attr")
        multi = bool(p.get("multi"))
        if not css:
            out[label] = [] if multi else ""
            continue
        try:
            els = soup.select(css)
        except Exception as e:
            log.warning("invalid CSS selector %r (label=%s): %s", css, label, e)
            els = []
        if not els:
            log.info("selector %r matched 0 elements (label=%s)", css, label)
        if multi:
            out[label] = [
                (el.get(attr, "") if attr else el.get_text(" ", strip=True))
                for el in els
            ]
        else:
            el = els[0] if els else None
            out[label] = (el.get(attr, "") if (el and attr)
                          else (el.get_text(" ", strip=True) if el else ""))
    return out


@traced("extractor")
def run_extraction(
    cleaned_html: str,
    section_picks: List[Dict[str, Any]],
    selector_picks: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Combine both pickers into a tabular result.

    Logic:
    - Scalar selectors + section snippets -> single row with all columns.
    - Multi selectors -> if all multi lists are same length, zip into rows;
      else store list in cell (single row).
    """
    sec_vals = extract_sections(cleaned_html, section_picks)
    sel_vals = extract_selectors(cleaned_html, selector_picks)

    multi_lists = {k: v for k, v in sel_vals.items() if isinstance(v, list)}
    scalar = {k: v for k, v in sel_vals.items() if not isinstance(v, list)}

    columns = list(sec_vals.keys()) + list(scalar.keys()) + list(multi_lists.keys())

    if multi_lists and len(set(len(v) for v in multi_lists.values())) == 1:
        n = len(next(iter(multi_lists.values())))
        rows = []
        for i in range(n):
            r = dict(sec_vals)
            r.update(scalar)
            for k, v in multi_lists.items():
                r[k] = v[i]
            rows.append(r)
        return rows, columns

    row = dict(sec_vals)
    row.update(scalar)
    row.update(multi_lists)
    return [row], columns
