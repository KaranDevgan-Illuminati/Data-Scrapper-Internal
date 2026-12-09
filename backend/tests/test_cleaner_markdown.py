"""Unit tests for DOM cleaner + markdown + section builder (no network)."""
from app.core.cleaner import clean_html, strip_noise
from app.core.markdown import html_to_markdown, build_sections
from bs4 import BeautifulSoup

SAMPLE = """
<html><head><title>T</title><style>.x{}</style></head>
<body>
  <nav>Menu</nav>
  <div class="cookie-banner">We use cookies</div>
  <main>
    <h1>Pizza Palace</h1>
    <p>Best pizza in town.</p>
    <h2>Reviews</h2>
    <ul><li>Great crust</li><li>Fast delivery</li></ul>
    <h2>Menu</h2>
    <p>Margherita, Pepperoni.</p>
  </main>
  <footer>copyright</footer>
  <script>alert(1)</script>
</body></html>
"""


def test_strip_noise_removes_scripts_nav_footer():
    soup = BeautifulSoup(SAMPLE, "lxml")
    strip_noise(soup)
    s = str(soup)
    assert "<script" not in s
    assert "<nav" not in s
    assert "<footer" not in s
    assert "cookie" not in s.lower()


def test_clean_html_keeps_main():
    cleaned = clean_html(SAMPLE, only_main=True)
    assert "Pizza Palace" in cleaned
    assert "Margherita" in cleaned
    assert "<script" not in cleaned


def test_html_to_markdown_headings_and_lists():
    md = html_to_markdown("<h1>Hello</h1><p>world</p><ul><li>a</li><li>b</li></ul>")
    assert "# Hello" in md
    assert "- a" in md and "- b" in md


def test_build_sections_splits_on_headings():
    cleaned = clean_html(SAMPLE, only_main=True)
    full_md, sections = build_sections(cleaned)
    headings = [s["heading"] for s in sections]
    assert "Pizza Palace" in headings
    assert "Reviews" in headings
    assert "Menu" in headings
    # each section has stable id + md body
    for s in sections:
        assert s["id"] and s["md"]
