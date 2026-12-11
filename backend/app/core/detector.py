"""
Auto-field detection.

Scans rendered HTML (raw + cleaned) and emits a list of **candidate columns**
the user can tick to export. No hard-coded keys like "rating" / "reviews"
beyond mild heuristic hints — detection is structural first (JSON-LD, meta,
microdata, repeated card groups) and only then falls back to class-name
heuristics.

Each candidate looks like:

    {
        "key":        "jsonld.Product.aggregateRating.ratingValue",
        "label":      "ratingValue",
        "kind":       "jsonld" | "meta" | "heading" | "microdata"
                       | "repeat_container" | "repeat_field" | "heuristic",
        "selector":   "section.cards .card .price"  # CSS; None for jsonld
        "attr":       "content"                     # or None
        "multi":      True,
        "samples":    ["₹499", "₹299", "₹999"],
        "count":      23,
        "group_id":   "section.cards .card",        # for repeat_field rows
        "jsonld_path": {"type": "Product", "path": ["offers","price"]}  # jsonld only
    }

The extractor understands `jsonld_path` natively (see extractor.py).
"""
from __future__ import annotations
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple
import json
import re

from bs4 import BeautifulSoup

from .logging_config import get_logger
from .tracing import traced

log = get_logger("detector")

# Only used as LAST-RESORT hints. Not required anywhere upstream.
HEURISTIC_KEYWORDS = [
    "price", "rating", "review", "name", "title", "author", "date",
    "comment", "score", "location", "address", "phone", "email",
    "category", "tag", "brand", "stock", "availability", "discount",
    "offer", "label", "status",
]

MAX_SAMPLE_LEN = 160
MAX_CANDIDATES = 200


# ----------- small helpers ----------- #
def _text(el, lim: int = MAX_SAMPLE_LEN) -> str:
    try:
        t = el.get_text(" ", strip=True)
    except Exception:
        return ""
    return (t or "")[:lim]


def _classes(el) -> List[str]:
    cls = el.get("class") or []
    return [c for c in cls if c and not c.startswith(("_", "css-", "sc-"))][:3]


def _sig(el) -> str:
    """Local signature: tag[.class1.class2]. Stable-ish selector token."""
    cs = _classes(el)
    return el.name + ("." + ".".join(cs) if cs else "")


def _nice_key(raw: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", raw).strip("_").lower() or "field"


# ----------- 1. <meta> + <title> ----------- #
def detect_meta(soup: BeautifulSoup) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    for m in soup.find_all("meta"):
        prop = m.get("property") or m.get("name") or m.get("itemprop")
        content = m.get("content")
        if not prop or not content:
            continue
        if prop in seen:
            continue
        seen.add(prop)
        attr_q = "property" if m.get("property") else ("name" if m.get("name") else "itemprop")
        out.append({
            "key": f"meta.{_nice_key(prop)}",
            "label": prop,
            "kind": "meta",
            "selector": f"meta[{attr_q}='{prop}']",
            "attr": "content",
            "multi": False,
            "samples": [content[:MAX_SAMPLE_LEN]],
            "count": 1,
        })
    if soup.title and soup.title.string:
        out.append({
            "key": "page.title", "label": "page title", "kind": "meta",
            "selector": "title", "attr": None, "multi": False,
            "samples": [soup.title.string.strip()[:MAX_SAMPLE_LEN]], "count": 1,
        })
    return out


# ----------- 2. JSON-LD ----------- #
def _walk_jsonld(node: Any, path: List[str], type_name: Optional[str],
                 sink: List[Tuple[Optional[str], Tuple[str, ...], Any]]) -> None:
    if isinstance(node, dict):
        t = node.get("@type")
        if isinstance(t, list):
            t = t[0] if t else None
        if isinstance(t, str):
            type_name = t
        for k, v in node.items():
            if k.startswith("@"):
                continue
            np = path + [k]
            if isinstance(v, (dict, list)):
                _walk_jsonld(v, np, type_name, sink)
            else:
                sink.append((type_name, tuple(np), v))
    elif isinstance(node, list):
        for item in node:
            _walk_jsonld(item, path, type_name, sink)


def detect_jsonld(soup: BeautifulSoup) -> List[Dict[str, Any]]:
    agg: Dict[Tuple[Optional[str], Tuple[str, ...]], List[str]] = defaultdict(list)
    for script in soup.find_all("script", {"type": "application/ld+json"}):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except Exception:
            # some sites emit multiple JSON concatenated — try best-effort
            try:
                data = json.loads(raw.replace("\n", " "))
            except Exception:
                continue
        nodes = data if isinstance(data, list) else [data]
        flat: List[Any] = []
        for n in nodes:
            if isinstance(n, dict) and isinstance(n.get("@graph"), list):
                flat.extend(n["@graph"])
            else:
                flat.append(n)
        leaves: List[Tuple[Optional[str], Tuple[str, ...], Any]] = []
        for nn in flat:
            _walk_jsonld(nn, [], None, leaves)
        for t, p, v in leaves:
            if not isinstance(v, (str, int, float, bool)):
                continue
            s = str(v).strip()
            if not s:
                continue
            agg[(t, p)].append(s)

    out = []
    for (t, p), vals in agg.items():
        uniq = list(dict.fromkeys(vals))
        key = "jsonld." + ((t + ".") if t else "") + ".".join(p)
        out.append({
            "key": key,
            "label": p[-1] if p else key,
            "kind": "jsonld",
            "selector": None,
            "attr": None,
            "multi": len(uniq) > 1,
            "samples": [v[:MAX_SAMPLE_LEN] for v in uniq[:3]],
            "count": len(vals),
            "jsonld_path": {"type": t, "path": list(p)},
        })
    return out


# ----------- 3. Microdata (itemprop) ----------- #
def detect_microdata(soup: BeautifulSoup) -> List[Dict[str, Any]]:
    out = []
    by_prop: Dict[str, List[Any]] = defaultdict(list)
    for el in soup.find_all(attrs={"itemprop": True}):
        prop = el.get("itemprop")
        if isinstance(prop, list):
            prop = prop[0] if prop else None
        if not prop:
            continue
        by_prop[prop].append(el)
    for prop, els in by_prop.items():
        samples = []
        for e in els[:3]:
            if e.has_attr("content"):
                samples.append(str(e["content"])[:MAX_SAMPLE_LEN])
            elif e.name == "meta":
                samples.append(str(e.get("content", ""))[:MAX_SAMPLE_LEN])
            else:
                samples.append(_text(e, 80))
        attr = "content" if any(e.has_attr("content") for e in els) else None
        out.append({
            "key": f"microdata.{_nice_key(prop)}",
            "label": prop,
            "kind": "microdata",
            "selector": f"[itemprop='{prop}']",
            "attr": attr,
            "multi": len(els) > 1,
            "samples": [s for s in samples if s],
            "count": len(els),
        })
    return out


# ----------- 4. Headings ----------- #
def detect_headings(soup: BeautifulSoup) -> List[Dict[str, Any]]:
    out = []
    for lvl in ("h1", "h2", "h3"):
        els = soup.find_all(lvl)
        els = [e for e in els if _text(e)]
        if not els:
            continue
        out.append({
            "key": f"headings.{lvl}",
            "label": f"{lvl.upper()} heading",
            "kind": "heading",
            "selector": lvl,
            "attr": None,
            "multi": len(els) > 1,
            "samples": [_text(e, 120) for e in els[:3]],
            "count": len(els),
        })
    return out


# ----------- 5. Repeated containers (cards / rows / listings) ----------- #
def detect_repeats(
    soup: BeautifulSoup,
    min_count: int = 3,
    max_groups: int = 6,
) -> List[Dict[str, Any]]:
    # Group siblings by (parent identity, local signature).
    groups: Dict[Tuple[int, str], List[Any]] = defaultdict(list)
    for el in soup.find_all(True):
        parent = el.parent
        if parent is None or parent.name in (None, "[document]"):
            continue
        sig = _sig(el)
        if "." not in sig:
            continue  # need class for stable selection
        groups[(id(parent), sig)].append(el)

    cards: List[Tuple[int, str, List[Any]]] = []
    for (_pid, sig), els in groups.items():
        if len(els) < min_count:
            continue
        if not any(_text(e) for e in els):
            continue
        cards.append((len(els), sig, els))
    cards.sort(key=lambda x: x[0], reverse=True)
    cards = cards[:max_groups]

    out: List[Dict[str, Any]] = []
    for count, sig, els in cards:
        card_sel = sig
        out.append({
            "key": f"card.{_nice_key(card_sel)}",
            "label": f"card: {card_sel}",
            "kind": "repeat_container",
            "selector": card_sel,
            "container_selector": card_sel,
            "field_selector": None,
            "attr": None,
            "multi": True,
            "samples": [_text(e, 120) for e in els[:3]],
            "count": count,
            "group_id": card_sel,
        })

        # Scan up to first 3 cards to collect sub-field candidates with stable class sigs
        sub_seen = set()
        for probe in els[:3]:
            for d in probe.find_all(True):
                csig = _sig(d)
                if "." not in csig:
                    continue
                if csig in sub_seen:
                    continue
                if not _text(d):
                    continue
                sub_seen.add(csig)

                full_sel = f"{card_sel} {csig}"
                samples: List[str] = []
                hit_cards = 0
                for card in els:
                    try:
                        got = card.select_one(csig)
                    except Exception:
                        got = None
                    if got is not None:
                        hit_cards += 1
                        if len(samples) < 3:
                            samples.append(_text(got, 80))
                if hit_cards < max(2, int(len(els) * 0.3)):
                    continue  # too sparse — not a real column

                # Try to infer a friendly label from class names
                label = ".".join(_classes(d)) or d.name
                # Boost obvious semantic labels
                for kw in HEURISTIC_KEYWORDS:
                    cls_str = " ".join(d.get("class") or []).lower()
                    if kw in cls_str:
                        label = kw
                        break

                out.append({
                    "key": f"{_nice_key(card_sel)}.{_nice_key(label)}",
                    "label": label,
                    "kind": "repeat_field",
                    "selector": full_sel,
                    "container_selector": card_sel,
                    "field_selector": csig,
                    "attr": None,
                    "multi": False,       # per-card: one value per outlet
                    "samples": samples,
                    "count": hit_cards,
                    "group_id": card_sel,
                })
    return out


# ----------- 6. Heuristic class-name scan (fallback) ----------- #
def detect_heuristic(soup: BeautifulSoup) -> List[Dict[str, Any]]:
    out = []
    for kw in HEURISTIC_KEYWORDS:
        sel = f"[class*='{kw}' i]"
        try:
            els = soup.select(sel)
        except Exception:
            # old lxml may not accept `i` flag — retry without it
            try:
                sel = f"[class*='{kw}']"
                els = soup.select(sel)
            except Exception:
                els = []
        els = [e for e in els if _text(e)]
        if not els:
            continue
        out.append({
            "key": f"heuristic.{kw}",
            "label": kw,
            "kind": "heuristic",
            "selector": sel,
            "attr": None,
            "multi": len(els) > 1,
            "samples": [_text(e, 80) for e in els[:3]],
            "count": len(els),
        })
    return out


# ----------- Orchestrator ----------- #
@traced("detector")
def detect_fields(raw_html: str, cleaned_html: str) -> Dict[str, Any]:
    """
    Returns {"candidates": [...]}  — see module docstring for schema.

    raw_html is used for meta/jsonld/microdata (cleaner strips <script>/<meta>).
    cleaned_html is used for headings/repeats/heuristics (less noise).
    """
    raw_soup = BeautifulSoup(raw_html or "", "lxml")
    clean_soup = BeautifulSoup(cleaned_html or raw_html or "", "lxml")

    candidates: List[Dict[str, Any]] = []
    try:
        candidates += detect_meta(raw_soup)
    except Exception as e:
        log.warning("meta detect failed: %s", e)
    try:
        candidates += detect_jsonld(raw_soup)
    except Exception as e:
        log.warning("jsonld detect failed: %s", e)
    try:
        candidates += detect_microdata(raw_soup)
    except Exception as e:
        log.warning("microdata detect failed: %s", e)
    try:
        candidates += detect_headings(clean_soup)
    except Exception as e:
        log.warning("heading detect failed: %s", e)
    try:
        candidates += detect_repeats(clean_soup)
    except Exception as e:
        log.warning("repeat detect failed: %s", e)
    try:
        candidates += detect_heuristic(clean_soup)
    except Exception as e:
        log.warning("heuristic detect failed: %s", e)

    # Dedupe by (key, selector, attr, jsonld_path)
    seen = set()
    uniq: List[Dict[str, Any]] = []
    for c in candidates:
        jp = c.get("jsonld_path")
        jp_t = (jp.get("type"), tuple(jp.get("path", []))) if jp else None
        k = (c["key"], c.get("selector"), c.get("attr"), jp_t)
        if k in seen:
            continue
        seen.add(k)
        uniq.append(c)

    # Rank: structured kinds first, then by count desc, then by label
    rank = {"jsonld": 0, "microdata": 1, "meta": 2, "heading": 3,
            "repeat_container": 4, "repeat_field": 4, "heuristic": 5}
    uniq.sort(key=lambda c: (rank.get(c["kind"], 9), -(c.get("count") or 0), c["key"]))

    log.info("detected %d candidates (kinds=%s)",
             len(uniq), {k: sum(1 for c in uniq if c["kind"] == k) for k in rank})

    return {"candidates": uniq[:MAX_CANDIDATES]}
