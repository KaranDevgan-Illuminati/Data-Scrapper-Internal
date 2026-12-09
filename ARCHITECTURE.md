# Illuminati · Architecture

Single-user self-hosted tool. FastAPI backend, React (Vite) frontend, SQLite
for jobs + URL cache + optional extraction history. Headless rendering via
Playwright (Chromium).

```
+------------------+   HTTPS / JSON   +------------------------------+
|   React + Vite   | <--------------> |   FastAPI (uvicorn)          |
|  (components,    |                  |   /scrape /crawl /map        |
|   pages, md      |                  |   /search /extract /export   |
|   viewer, pick)  |                  |   /jobs  +  BackgroundTasks  |
+------------------+                  +---------------+--------------+
                                                      |
                 +-----------------------+------------+------------+
                 |                       |                         |
          +------v------+        +-------v--------+        +-------v--------+
          |  Renderer   |        |   Cleaner /    |        |   Services:    |
          |  Playwright |        |   Markdown /   |        |   scrape/crawl |
          |  + stealth  |        |   Extractor    |        |   mapper/search|
          +-------------+        +----------------+        +-------+--------+
                 |                                                 |
          +------v-----------+          +----------------+   +-----v-------+
          |  Proxy pool (env)|          |  Cache (SQLite)|<--+  URL cache  |
          +------------------+          +----------------+   +-------------+
                                        |  Jobs (SQLite)  |
                                        +-----------------+
```

---

## Repository layout

```
backend/
  requirements.txt
  pytest.ini
  app/
    main.py                 FastAPI routes + wiring + background task shim
    database.py             SQLAlchemy engine/session
    models.py               Job, CacheEntry, Extraction
    schemas.py              Pydantic request/response models
    exporters.py            CSV / JSON / XLSX / MD writers
    core/
      logging_config.py     Central logging: coloured console + rotating files
      tracing.py            @traced decorator + arg redaction
      renderer.py           Playwright browser pool + stealth + jitter
      proxy.py              Round-robin proxy pool from ILLUMINATI_PROXIES
      cleaner.py            DOM strip + main-content extraction
      markdown.py           HTML -> MD + heading section splitter
      extractor.py          Apply user picks (sections + CSS) -> rows
      cache.py              Keyed cache with TTL
    services/
      scrape.py             /scrape pipeline (render -> clean -> md -> cache)
      crawl.py              BFS crawl job runner with progress updates
      mapper.py             robots + sitemap + shallow HTML URL discovery
      search.py             DuckDuckGo wrapper + optional per-result scrape
  tests/
    conftest.py             uses temp SQLite
    test_cleaner_markdown.py
    test_extractor.py
    test_exporters.py
    test_api_offline.py     FastAPI TestClient, Playwright + DDG patched
    test_live_scrape.py     opt-in live network (RUN_LIVE=1)
  storage/screenshots/      served at /static/screenshots

frontend/
  src/
    App.jsx                 sidebar shell + page router
    api.js                  thin JSON client
    main.jsx  index.css
    components/
      Toast.jsx             global toast context
      RenderOptions.jsx     shared render-opts editor (collapsible)
      MarkdownPane.jsx      styled react-markdown viewer
      SectionPicker.jsx     heading tree w/ checkboxes (scrollable)
      SelectorPicker.jsx    CSS selector list editor
      ClickPickFrame.jsx    sandboxed iframe; emits selector on click
      DownloadBar.jsx       CSV/JSON/XLSX/MD buttons
    pages/
      ScrapePage.jsx        URL input + preview + picker + extraction table
      CrawlPage.jsx         job start + progress bar + results table
      MapPage.jsx           URL discovery + filter + download
      SearchPage.jsx        query + result list + per-result MD
      JobsPage.jsx          list background jobs

README.md
ARCHITECTURE.md             (this file)
SAMPLE-USECASE.md           Swiggy / Zomato / Dominos walkthroughs
start.sh                    dev launcher
```

---

## Request lifecycle

### /scrape (sync)

```
client -> POST /api/scrape {url, render, formats, include/exclude tags}
   main.scrape()
      -> services.scrape.scrape_single(db, url, opts, formats, ...)
            1. core.cache.make_key(url, salient_opts)
            2. core.cache.get(...) if use_cache
                 - hit  -> rebuild sections from cached html, return
                 - miss -> continue
            3. core.renderer.render(url, opts)
                 - get_browser (singleton)
                 - new BrowserContext w/ rotating UA + proxy_mod.get_proxy
                 - playwright_stealth.stealth_async(page)
                 - page.goto(wait_until), wait_for_selector, wait_ms
                 - mouse jitter + partial scroll
                 - returns html, title, final_url, links, screenshot_path
            4. core.cleaner.clean_html(raw, include/exclude, only_main)
                 - extract_main: readability -> trafilatura -> body
                 - strip_noise: script/style/nav/footer + popup regex
            5. core.markdown.build_sections(cleaned_html)
                 - walks top-level children, splits on <h1..h6>
                 - each section -> {id: sha1(heading|snippet)[:10], md}
            6. core.cache.put(key, url, {html, markdown, title, links, ss, meta})
   <- ScrapeResponse {url, title, markdown, html, links, sections, screenshot_url, cached, meta}
```

### /crawl (async job)

```
POST /api/crawl -> creates Job row, BackgroundTasks runs _run_crawl_in_bg:
   fresh SessionLocal + asyncio.run(crawl_svc.crawl(db, job_id, params))
   services.crawl.crawl:
      seed queue with [root] and (optionally) sitemap urls
      while queue and len(results) < max_pages:
         pop url, filter (same_domain, include/exclude regex)
         job.progress = N/max, job.message = current url, db.commit()
         scrape_single(url) -> record (md, title, links_count)
         enqueue its links up to max_depth
      job.status = done, job.result = {pages, total}

GET /api/jobs/{id}  -> JobStatus (polled by UI every 1.2s)
```

### /map (sync, no JS render)

```
services.mapper.map_site(url):
   httpx fetch /robots.txt -> parse 'Sitemap:' lines
   try /sitemap.xml, /sitemap_index.xml, /sitemap-index.xml
   recursively parse <sitemap>/<url><loc>
   shallow <a href> scan of homepage for backup
   filter same-domain (tldextract), optional substring, limit
```

### /search

```
services.search.ddg_search(q)  -> [{title, url, snippet}]  via duckduckgo_search.DDGS
if scrape_results: for each -> scrape_single(url) and attach markdown
```

### /extract (section + selector picks)

```
POST /api/extract {url, sections[{id,label}], selectors[{css,label,attr,multi}]}
   look up cached cleaned html (same key scheme as /scrape)
   if miss: re-scrape with formats=['html'] to repopulate cache
   core.extractor.run_extraction(cleaned_html, section_picks, selector_picks):
      extract_sections: look up section by id, md as cell value
      extract_selectors: scalar (first match) vs multi (list)
      if all multi lists share length -> zip into N rows
      else -> single row, lists go in their own cells
   return {rows, columns}
```

### /export

```
exporters.export(fmt, rows, columns) -> (bytes, media_type, ext)
StreamingResponse with Content-Disposition header.
```

---

## Key design decisions

| Concern | Choice | Why |
|---|---|---|
| JS render | Playwright Chromium | Most reliable JS + strong stealth ecosystem. One browser, many contexts = isolation + speed. |
| Anti-bot | stealth + UA pool + jitter + proxy pool + configurable waits | Covers ~80% of commercial anti-bot without paid services. User can plug in paid residential proxies via `ILLUMINATI_PROXIES`. |
| Main-content | readability → trafilatura → `<body>` | Readability is fast + deterministic for article-like pages; trafilatura handles weirder layouts; raw body is safety net. |
| MD lib | `markdownify` | Preserves headings, tables, lists, links; small; forgiving. |
| Section splitter | Custom walk on top-level children | Produces deterministic ids for the UI picker; keeps intro text that has no heading. |
| Cache | SQLite table, key = sha256(url+salient_opts), TTL per request | Zero-dep, survives restarts, cheap for single user. |
| Jobs | SQLite row + `BackgroundTasks` w/ fresh SessionLocal | No celery/redis needed; polling model keeps UI responsive. |
| Search | duckduckgo-search | No API key. Users can swap in SerpAPI later by replacing `search.ddg_search`. |
| Screenshot storage | local FS, served at `/static/screenshots` | Matches "free storage" ask. Pluggable: swap for S3 by changing `ILLUMINATI_SCREENSHOT_DIR` and mount path. |
| Click-to-pick selector | sandboxed iframe + injected JS + `postMessage` | Works for any cleaned HTML; no cross-origin because iframe is same-origin srcdoc. |

---

## Function reference (public surface)

### `core/renderer.py`
- `async get_browser() -> Browser` — singleton launcher.
- `async shutdown()` — close browser (used on FastAPI shutdown event).
- `async render(url, opts) -> dict` — returns `{html, title, final_url, links[], screenshot_path, status, ua_used, proxy_used, engine_used}`. Retries with exponential backoff on `PWError`; raises `RenderError(info={kind, hint, engine, attempts, url})` when exhausted.
- `classify_error(exc) -> {kind, hint}` — maps Playwright `net::*` errors to actionable categories (`anti_bot_http2_reset`, `connection_reset`, `proxy_failure`, `navigation_timeout`, `dns`, `tls`, `redirect_loop`, `aborted`, `unknown`).
- `RenderError` — custom exception; FastAPI handler maps it to HTTP 502 with the full `{kind, hint, attempts, engine, url, request_id}` body for the frontend.

### `core/proxy.py`
- `get_proxy(override=None) -> str|None` — returns next proxy from pool.
- `playwright_proxy(url) -> dict|None` — converts to Playwright proxy config.
- `reload()` — force re-read of env var.

### `core/cleaner.py`
- `clean_html(raw_html, include_tags=None, exclude_tags=None, only_main=True) -> str`
- `strip_noise(soup, extra_drop=None) -> None` (in place)
- `extract_main(raw_html) -> str`

### `core/markdown.py`
- `html_to_markdown(html) -> str`
- `build_sections(cleaned_html) -> (full_md, [{id, level, heading, anchor, md}])`

### `core/extractor.py`
- `extract_sections(html, picks) -> {label: md}`
- `extract_selectors(html, picks) -> {label: value|list}`
- `run_extraction(html, sec_picks, sel_picks) -> (rows, columns)`

### `core/cache.py`
- `make_key(url, opts) -> str`
- `get(db, key, ttl) -> CacheEntry|None`
- `put(db, key, url, payload) -> None`

### `services/scrape.py`
- `async scrape_single(db, url, render_opts, formats, include_tags, exclude_tags, only_main_content) -> dict`

### `services/crawl.py`
- `async crawl(db, job_id, params) -> None` — writes to Job row as it progresses.

### `services/mapper.py`
- `map_site(url, include_subdomains, limit, search) -> {url, total, urls, sources}`

### `services/search.py`
- `ddg_search(query, limit, region) -> [{title, url, snippet}]`
- `async search_and_scrape(db, query, limit, region, scrape_results, render_opts) -> list`

### `exporters.py`
- `export(fmt, rows, columns=None) -> (bytes, media_type, ext)` — fmt in `csv|json|xlsx|md`.

---

## Logging & error handling

Centralised in `core/logging_config.py`. Called **before** anything else in `main.py`.

- **Handlers**: coloured stdout + `logs/illuminati.log` (rotating 5 MB × 5) + `logs/illuminati-errors.log` (WARN+ only).
- **Format**: `LEVEL [request_id] logger:function:line  message`.
- **Correlation**: `ContextFilter` injects `request_id_var` (a `contextvars.ContextVar`) into every log record. `RequestContextMiddleware` reads inbound `X-Request-ID` header (or creates one) and sets the contextvar for the whole request + any background task launched from it (we explicitly re-set in `_run_crawl_in_bg`).
- **Access log**: middleware emits `HTTP METHOD PATH client=...` on entry and `HTTP METHOD PATH -> STATUS dur=Nms` on exit.
- **Exception handlers**:
  - `HTTPException` -> WARNING log, JSON `{error, status, detail, path, request_id}`.
  - Anything else -> ERROR log with full stack, JSON adds `trace[]` (last 15 frames) for client-side debugging.
- **Function tracing**: `@traced(component)` decorator in `tracing.py`. Sync + async. Logs entry with redacted args (sensitive keys stripped, long strings truncated), exit duration, and exception with stack. All critical pipeline functions (`render`, `extract_main`, `clean_html`, `build_sections`, `run_extraction`, `scrape_single`, `map_site`, `ddg_search`, `search_and_scrape`) are wrapped.
- **Env knobs**: `ILLUMINATI_LOG_LEVEL`, `ILLUMINATI_LOG_JSON`, `ILLUMINATI_LOG_DIR`.
- **Noisy libs** (httpx, urllib3, playwright, duckduckgo_search, readability) pinned to WARNING so we don't drown in library chatter.

Every HTTP response header includes `X-Request-ID`; the frontend `api.js` extracts it and embeds in thrown Error messages so UI toasts show `(req=abc123)` which is greppable in logs.

## Testing strategy

| Layer | File | Needs network? |
|---|---|---|
| DOM cleaner / MD | `test_cleaner_markdown.py` | No |
| Extractor | `test_extractor.py` | No |
| Exporters | `test_exporters.py` | No |
| API (end-to-end) | `test_api_offline.py` | No — Playwright + DDG monkey-patched |
| Live Playwright smoke | `test_live_scrape.py` | Yes (RUN_LIVE=1) |

Run:
```bash
cd backend && pytest -q
```

---

## Extending

- **Add a new export format**: register in `exporters.export()`.
- **Add a search provider**: implement `services/search.py::ddg_search` alt; keep the signature.
- **Swap storage backend**: change `ILLUMINATI_SCREENSHOT_DIR` to a FUSE-mounted S3 bucket, or edit the `StaticFiles` mount.
- **Plug an LLM layer**: wrap `/extract` post-processing — feed `rows` + prompt to an LLM and map to a user schema.
