# Illuminati · JS-aware Data Scraper

Firecrawl-style self-hosted scraping toolkit. Renders JavaScript, strips boilerplate,
emits clean Markdown, and lets non-tech users **pick exactly which parts to export**
(as CSV / JSON / XLSX / Markdown).

Four core capabilities (REST endpoints + UI pages):

| Endpoint | UI page | What it does |
|---|---|---|
| `POST /api/scrape` | **Scrape** | Render single URL, strip clutter, return MD + HTML + links (+ optional screenshot). |
| `POST /api/crawl`  | **Crawl**  | BFS over a site. Background job; poll `/api/jobs/{id}`. |
| `POST /api/map`    | **Map**    | Fast URL discovery via robots.txt + sitemap.xml + shallow link scan. |
| `POST /api/search` | **Search** | DuckDuckGo query → scrape top N results → return MD per hit. |
| `POST /api/extract`| (built into Scrape page) | Apply the user's picks (sections + CSS selectors) to cached page. |
| `POST /api/export` | (Download buttons) | Convert rows to CSV / JSON / XLSX / MD. |

---

## How the three Firecrawl bottlenecks are solved

1. **Headless rendering + anti-bot**
   - `playwright` Chromium headless, one browser reused, fresh BrowserContext per request.
   - `playwright-stealth` patches navigator props.
   - Rotating UA pool, random mouse/scroll jitter.
   - Proxy rotation via env var `ILLUMINATI_PROXIES="http://u:p@h:p,http://h2:p"` (round-robin).
   - Configurable `wait_until`, `wait_for_selector`, `wait_ms`, `timeout_ms`.

2. **Noise / boilerplate stripping**
   - `readability-lxml` picks the main block, fallback `trafilatura`, fallback raw `<body>`.
   - `BeautifulSoup` drops `<script> <style> <nav> <footer> <aside> <form> <iframe>`.
   - Heuristic pass kills cookie-banner / GDPR / popup / paywall / modal elements.
   - User overrides: `include_tags`, `exclude_tags`.

3. **LLM-ready formatting**
   - `markdownify` on the cleaned DOM — preserves H1-H6, tables, lists, links.
   - Output is additionally split into **sections** by headings — each section has a stable id used by the UI's checkbox picker.

---

## Install & run

### Requirements
- Python 3.10+
- Node 18+
- ~400 MB disk (Playwright Chromium)

### One-shot
```bash
./start.sh
```
Backend on `http://127.0.0.1:8000`, frontend on `http://127.0.0.1:5173`.

### Manual

**Backend**
```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium firefox
uvicorn app.main:app --reload
```

**Frontend**
```bash
cd frontend
npm install
npm run dev
```

### Environment variables
| Var | Default | Purpose |
|---|---|---|
| `ILLUMINATI_DB` | `illuminati.db` | SQLite path |
| `ILLUMINATI_SCREENSHOT_DIR` | `storage/screenshots` | Where PNGs are saved |
| `ILLUMINATI_PROXIES` | *(empty)* | Comma-separated proxy list for rotation |
| `ILLUMINATI_LOG_LEVEL` | `INFO` | `DEBUG` to see every function entry/exit/args |
| `ILLUMINATI_LOG_JSON` | `0` | `1` for JSON log lines (log aggregators) |
| `ILLUMINATI_LOG_DIR` | `logs` | Directory for rotating log files |
| `ILLUMINATI_DISABLE_HTTP2` | `0` | `1` passes `--disable-http2` to Chromium (bypasses some Akamai HTTP/2 RST errors) |

### Debugging / logs
- Console: coloured, with `[request_id] module:function:line  message`.
- Files (rotating, kept across restarts):
  - `logs/illuminati.log` — everything at DEBUG and up
  - `logs/illuminati-errors.log` — WARNING / ERROR / exceptions with stack
- Every HTTP response carries an `X-Request-ID` header. On any error the JSON body includes `request_id`, `error` (exception class), `detail`, and a trimmed stack `trace[]`.
- To correlate a user report to logs:
  ```bash
  grep '\[abc-trace-123\]' logs/illuminati.log
  ```
- Turn on verbose tracing for one run: `ILLUMINATI_LOG_LEVEL=DEBUG ./start.sh` — every `@traced` function logs entry args, exit duration, and full stack on exception.

---

## Using the UI (for non-techs)

1. **Scrape** page → paste URL → click **Scrape**.
2. Preview shows clean Markdown (not raw JS DOM).
3. Left panel: pick what you want.
   - **Sections** tab — checkbox tree of headings.
   - **CSS** tab — type CSS selectors (optionally attribute, multi).
   - **Click-pick** tab — enable, switch preview to **HTML**, click element.
4. Click **Extract →** — rows + columns appear below.
5. Click **CSV / JSON / XLSX / MD** to download.

The **Crawl** page runs in background; the UI polls progress — you can switch pages, come back later, or open **Jobs**.

---

## API quick reference

```bash
# Scrape
curl -X POST localhost:8000/api/scrape \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com","formats":["markdown","links"]}'

# Crawl
curl -X POST localhost:8000/api/crawl \
  -d '{"url":"https://example.com","max_depth":2,"max_pages":20}' \
  -H 'Content-Type: application/json'
# -> {"job_id":"...","status":"pending"}
curl localhost:8000/api/jobs/<id>

# Map
curl -X POST localhost:8000/api/map -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com","limit":100}'

# Search + scrape
curl -X POST localhost:8000/api/search -H 'Content-Type: application/json' \
  -d '{"query":"best pizza nyc","limit":5,"scrape_results":true}'

# Extract (reuses cache)
curl -X POST localhost:8000/api/extract -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com","selectors":[{"css":"h1","label":"title"}]}'
```

See `ARCHITECTURE.md` for the module map and `SAMPLE-USECASE.md` for concrete walkthroughs on Swiggy / Zomato / Dominos.

---

## Tests
```bash
cd backend
pytest -q                # offline + unit tests, no network needed
RUN_LIVE=1 pytest -q     # add live Playwright tests against example.com
```

The offline suite covers cleaner, markdown, section builder, extractor, exporters,
and all five API endpoints via monkey-patched Playwright + DDG.

---

## Anti-bot cheat sheet

When `/api/scrape` returns **502 RenderError**, the JSON body includes `kind` and `hint`:

| `kind` | What it means | What to try |
|---|---|---|
| `anti_bot_http2_reset` | `ERR_HTTP2_PROTOCOL_ERROR` — Akamai/Cloudflare reset the HTTP/2 stream based on your TLS/HTTP/2 fingerprint (common on Zomato, Swiggy, big retail). | 1) Set **engine = firefox** in render options.<br>2) Export `ILLUMINATI_DISABLE_HTTP2=1` and restart.<br>3) Add a **residential proxy** to `ILLUMINATI_PROXIES`.<br>4) Enable **Block images/fonts/css** to reduce handshake surface. |
| `connection_reset` | Mid-flight TCP RST | Rely on retries; swap proxy; try firefox. |
| `proxy_failure` | Tunnel to proxy failed | Check `ILLUMINATI_PROXIES` creds + reachability. |
| `navigation_timeout` | Didn't hit `wait_until` state | Switch `wait_until` to `domcontentloaded`, raise `timeout_ms`, or set `wait_for_selector` on a known-stable element. |
| `redirect_loop` | Geofence / cookie wall loop | Change locale/UA or proxy region. |
| `dns` | URL unresolvable | Fix URL / network. |
| `tls` | Cert mismatch | Enable `ignore_https_errors` if intentional. |

**Unavoidable limits of stock Playwright**: TLS/JA3 fingerprint still identifies as Chromium. For heavily-protected sites (Akamai Bot Manager, DataDome, PerimeterX, Kasada) you need **one** of:
- Residential proxies (Bright Data, Smartproxy, Oxylabs — plug into `ILLUMINATI_PROXIES`).
- Patched browsers: swap `playwright` for [`patchright`](https://github.com/Kaliiiiiiiiii-Vinyzu/patchright-python) or `rebrowser-playwright`.
- Managed unblocking services (ScrapingBee, ZenRows, Firecrawl itself).

## Future hooks
- LLM mapping layer onto predefined JSON Schema (currently out of scope).
- Multi-user auth + per-user job isolation.
- Element-click picker on authenticated pages (via tunneled rendering).
