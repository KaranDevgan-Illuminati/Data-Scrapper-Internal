"""Unit tests for the extraction engine (section + selector picks)."""
from app.core.markdown import build_sections
from app.core.cleaner import clean_html
from app.core.extractor import run_extraction, extract_selectors

HTML = """
<main>
  <h1>Outlet Alpha</h1>
  <p>Rating: <span class="rating">4.6</span></p>
  <h2>Reviews</h2>
  <div class="review">Excellent food</div>
  <div class="review">Great service</div>
  <div class="review">Will come again</div>
  <a class="menu" href="/menu.pdf">Menu PDF</a>
</main>
"""


def test_selector_scalar_and_multi():
    cleaned = clean_html(HTML, only_main=True)
    vals = extract_selectors(cleaned, [
        {"css": ".rating", "label": "rating"},
        {"css": ".review", "label": "reviews", "multi": True},
        {"css": "a.menu", "label": "menu_url", "attr": "href"},
    ])
    assert vals["rating"] == "4.6"
    assert len(vals["reviews"]) == 3
    assert vals["menu_url"].endswith("menu.pdf")


def test_run_extraction_zips_equal_multi_lists():
    cleaned = clean_html(HTML, only_main=True)
    rows, cols = run_extraction(
        cleaned,
        section_picks=[],
        selector_picks=[
            {"css": ".review", "label": "review", "multi": True},
        ],
    )
    assert len(rows) == 3
    assert rows[0]["review"] == "Excellent food"


def test_run_extraction_with_section():
    cleaned = clean_html(HTML, only_main=True)
    _, sections = build_sections(cleaned)
    reviews_sec = next(s for s in sections if s["heading"].lower() == "reviews")
    rows, cols = run_extraction(
        cleaned,
        section_picks=[{"id": reviews_sec["id"], "label": "reviews_md"}],
        selector_picks=[{"css": ".rating", "label": "rating"}],
    )
    assert "reviews_md" in rows[0] and "rating" in rows[0]
    assert "Excellent food" in rows[0]["reviews_md"]
