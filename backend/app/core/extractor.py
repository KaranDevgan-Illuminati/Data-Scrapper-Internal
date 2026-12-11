"""
User-driven extraction:
- section picks (by section id from /scrape output)
- CSS selector picks (optionally attribute, optionally multi)

Both operate on the *cleaned* HTML (so boilerplate already gone).
"""
from __future__ import annotations
from typing import Dict, Any, List, Tuple, Optional
import json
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


def _collect_jsonld(raw_html: str) -> List[Dict[str, Any]]:
    """Return flat list of JSON-LD root objects (expanding @graph)."""
    if not raw_html:
        return []
    soup = BeautifulSoup(raw_html, "lxml")
    out: List[Dict[str, Any]] = []
    for sc in soup.find_all("script", {"type": "application/ld+json"}):
        txt = sc.string or sc.get_text() or ""
        if not txt.strip():
            continue
        try:
            data = json.loads(txt)
        except Exception:
            try:
                data = json.loads(txt.replace("\n", " "))
            except Exception:
                continue
        nodes = data if isinstance(data, list) else [data]
        for n in nodes:
            if isinstance(n, dict) and isinstance(n.get("@graph"), list):
                out.extend([x for x in n["@graph"] if isinstance(x, dict)])
            elif isinstance(n, dict):
                out.append(n)
    return out


def _jsonld_lookup(nodes: List[Dict[str, Any]], type_name: Optional[str],
                  path: List[str]) -> List[Any]:
    """Walk JSON-LD root nodes, yielding every leaf value matching path
    (and optionally @type == type_name somewhere along the chain)."""
    results: List[Any] = []

    def walk(node: Any, p_idx: int, type_seen: Optional[str]):
        if isinstance(node, dict):
            t = node.get("@type")
            if isinstance(t, list):
                t = t[0] if t else None
            if isinstance(t, str):
                type_seen = t
            if p_idx >= len(path):
                return
            key = path[p_idx]
            if key in node:
                nxt = node[key]
                if p_idx == len(path) - 1:
                    if isinstance(nxt, (str, int, float, bool)):
                        if type_name is None or type_seen == type_name:
                            results.append(nxt)
                    elif isinstance(nxt, list):
                        for v in nxt:
                            if isinstance(v, (str, int, float, bool)):
                                if type_name is None or type_seen == type_name:
                                    results.append(v)
                    elif isinstance(nxt, dict):
                        # last key points to object — emit its 'name'/'@value' if any
                        for k2 in ("name", "@value", "value"):
                            if k2 in nxt and isinstance(nxt[k2], (str, int, float, bool)):
                                if type_name is None or type_seen == type_name:
                                    results.append(nxt[k2])
                                break
                else:
                    walk(nxt, p_idx + 1, type_seen)
            # also recurse into children to catch nested matches
            for v in node.values():
                if isinstance(v, (dict, list)):
                    walk(v, p_idx, type_seen)
        elif isinstance(node, list):
            for item in node:
                walk(item, p_idx, type_seen)

    for n in nodes:
        walk(n, 0, None)
    # dedupe preserving order
    seen = set(); uniq = []
    for v in results:
        if v in seen: continue
        seen.add(v); uniq.append(v)
    return uniq


@traced("extractor")
def extract_selectors(
    cleaned_html: str,
    selector_picks: List[Dict[str, Any]],
    raw_html: str = "",
) -> Dict[str, Any]:
    """
    For each selector pick returns {label: value|list}.
    If multi=True -> list of texts/attrs; else first match.

    Supports three pick shapes:
      - CSS text:      {css, label, attr?, multi?}
      - CSS attribute: as above with attr set
      - JSON-LD path:  {label, jsonld_path: {type, path: [...]}, multi?}
    """
    soup = BeautifulSoup(cleaned_html or "", "lxml")
    jsonld_nodes = None  # lazy
    out: Dict[str, Any] = {}
    for p in selector_picks:
        label = p.get("label") or p.get("css") or "field"
        attr = p.get("attr")
        multi = bool(p.get("multi"))
        jp = p.get("jsonld_path")

        if jp:
            if jsonld_nodes is None:
                jsonld_nodes = _collect_jsonld(raw_html or cleaned_html)
            vals = _jsonld_lookup(jsonld_nodes, jp.get("type"), jp.get("path") or [])
            out[label] = vals if multi else (vals[0] if vals else "")
            if not vals:
                log.info("jsonld path %r matched nothing (label=%s)", jp, label)
            continue

        css = (p.get("css") or "").strip()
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


def _extract_card_cell(card, pick: Dict[str, Any]) -> Any:
    """Run one SelectorPick against a single card element. Returns scalar or list."""
    fsel = pick.get("field_selector") or ""
    attr = pick.get("attr")
    multi = bool(pick.get("multi"))
    if not fsel:
        # pick represents the container itself -> emit full text
        return card.get_text(" ", strip=True)
    try:
        if multi:
            els = card.select(fsel)
            return [(e.get(attr, "") if attr else e.get_text(" ", strip=True)) for e in els]
        el = card.select_one(fsel)
        if el is None:
            return ""
        return el.get(attr, "") if attr else el.get_text(" ", strip=True)
    except Exception as e:
        log.warning("card field %r failed: %s", fsel, e)
        return "" if not multi else []


@traced("extractor")
def run_extraction(
    cleaned_html: str,
    section_picks: List[Dict[str, Any]],
    selector_picks: List[Dict[str, Any]],
    raw_html: str = "",
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Build a clean tabular result from mixed picks.

    Strategy:
      1. **Card-aware (preferred).** Any selector pick with both
         `container_selector` and `field_selector` is treated as a column that
         lives inside a repeating card (an outlet, product, review…). Picks
         are grouped by container_selector; the group with the most picks
         becomes the *row driver*. We select all containers and, for each one,
         run every field selector INSIDE that container — producing one row
         per card with N aligned columns.
      2. **Scalar broadcast.** Section snippets, JSON-LD / meta / microdata /
         non-card CSS picks (including raw CSS without container context) are
         treated as page-level scalars and broadcast (duplicated) on every
         card row — so a page-level rating appears alongside every outlet row.
      3. **Fallback.** If no card picks exist, we revert to the legacy single
         row (with multi lists zipped when lengths agree).

    This is what makes a user pick like `[name, rating, reviews, location]`
    across 5 outlet cards come out as a proper 5 × 4 grid in CSV / XLSX.
    """
    sec_vals = extract_sections(cleaned_html, section_picks)

    # Partition selector picks
    card_picks: List[Dict[str, Any]] = []
    page_picks: List[Dict[str, Any]] = []
    for p in selector_picks:
        if p.get("container_selector") and (p.get("field_selector") or p.get("kind") == "repeat_container"):
            card_picks.append(p)
        else:
            page_picks.append(p)

    page_vals = extract_selectors(cleaned_html, page_picks, raw_html=raw_html)

    # No card picks -> legacy single-row behaviour
    if not card_picks:
        multi_lists = {k: v for k, v in page_vals.items() if isinstance(v, list)}
        scalar = {k: v for k, v in page_vals.items() if not isinstance(v, list)}
        columns = list(sec_vals.keys()) + list(scalar.keys()) + list(multi_lists.keys())
        if multi_lists and len(set(len(v) for v in multi_lists.values())) == 1:
            n = len(next(iter(multi_lists.values())))
            rows: List[Dict[str, Any]] = []
            for i in range(n):
                r = dict(sec_vals); r.update(scalar)
                for k, v in multi_lists.items():
                    r[k] = v[i]
                rows.append(r)
            return rows, columns
        row = dict(sec_vals); row.update(scalar); row.update(multi_lists)
        return [row], columns

    # Group card picks by container
    from collections import defaultdict
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in card_picks:
        groups[p["container_selector"]].append(p)

    # Dominant group = highest number of picks (ties broken by largest container match)
    soup = BeautifulSoup(cleaned_html or "", "lxml")

    def _cards_for(sel: str):
        try:
            return soup.select(sel)
        except Exception as e:
            log.warning("invalid container selector %r: %s", sel, e)
            return []

    group_order = sorted(groups.keys(),
                         key=lambda g: (len(groups[g]), len(_cards_for(g))),
                         reverse=True)
    dominant = group_order[0]
    dom_picks = groups[dominant]
    extras = group_order[1:]

    cards = _cards_for(dominant)
    log.info("card-aware extract: driver=%r picks=%d cards=%d (secondary groups skipped=%d)",
             dominant, len(dom_picks), len(cards), len(extras))

    # Split page vals into scalar vs list (so we can broadcast or zip)
    page_scalar = {k: v for k, v in page_vals.items() if not isinstance(v, list)}
    page_lists  = {k: v for k, v in page_vals.items() if isinstance(v, list)}

    rows: List[Dict[str, Any]] = []
    for i, card in enumerate(cards):
        r: Dict[str, Any] = {}
        # Sections first (page-level snippets)
        r.update(sec_vals)
        # Page scalars broadcast
        r.update(page_scalar)
        # Page lists: zip if length matches card count, else dump list
        for k, lst in page_lists.items():
            if len(lst) == len(cards):
                r[k] = lst[i]
            else:
                r[k] = ", ".join(str(x) for x in lst[:5])
        # Card picks
        used_labels: Dict[str, int] = {}
        for p in dom_picks:
            label = p.get("label") or p.get("field_selector") or p.get("css") or "field"
            if label in used_labels:
                used_labels[label] += 1
                label = f"{label}_{used_labels[label]}"
            else:
                used_labels[label] = 0
            r[label] = _extract_card_cell(card, p)
        rows.append(r)

    # Column order: sections, page scalars, page lists, then card columns in pick order
    columns: List[str] = []
    seen = set()
    def _add(c):
        if c not in seen:
            seen.add(c); columns.append(c)
    for k in sec_vals.keys():   _add(k)
    for k in page_scalar.keys(): _add(k)
    for k in page_lists.keys():  _add(k)
    for p in dom_picks:
        _add(p.get("label") or p.get("field_selector") or p.get("css") or "field")

    if not rows:
        # Container selector matched nothing — fall back to page-level single row
        log.warning("card driver %r matched 0 elements; falling back to single row", dominant)
        single = {}
        single.update(sec_vals); single.update(page_scalar); single.update(page_lists)
        return [single], columns

    return rows, columns
