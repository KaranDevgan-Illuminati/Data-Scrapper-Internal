# Sample Use-cases

Concrete walkthroughs — each shows input URL, suggested render options,
and example selectors/sections that yield usable business data.

> ⚠️ Respect each site's ToS and robots.txt. These examples are illustrative.
> Many of these pages are heavily JS-rendered, so always keep `wait_until: networkidle`
> or set a `wait_for_selector` for the specific list you want.

---

## 1. Swiggy — Outlet reviews + rating

**URL pattern**: `https://www.swiggy.com/restaurants/<slug>-<id>`

**Render options**:
- `engine`: **firefox** (chromium often gets `ERR_HTTP2_PROTOCOL_ERROR` from Akamai)
- `wait_until`: `networkidle`
- `wait_for_selector`: `[data-testid="restaurant-name"]` (or any stable testid)
- `wait_ms`: 1000
- `stealth`: ON
- `block_resources`: ON (speeds up, reduces fingerprint surface)
- A **residential proxy** in `ILLUMINATI_PROXIES` dramatically improves success rate

**Likely picks**
| Field | Method | Example value |
|---|---|---|
| `restaurant_name` | CSS selector | `h1` (first heading in main content) |
| `rating` | CSS selector | `[class*="RestaurantRatings"]` or Click-pick on star widget |
| `address` | Section pick | heading "Address" |
| `menu_categories` | CSS selector `multi=true` | `[data-testid="menu-category-title"]` |
| `review_texts` | CSS selector `multi=true` | `[data-testid="review-card"] p` |

**Expected output**: 1 row per review (reviews are zipped as `multi`), with scalar
restaurant_name + rating + address copied into every row.
Download as CSV for sheet import.



---

## 2. Zomato — Restaurant details

**URL pattern**: `https://www.zomato.com/<city>/<restaurant-slug>/order`
or `.../reviews`

**Render options**:
- `engine`: **firefox** (strongly recommended; Zomato uses Akamai Bot Manager which resets Chromium HTTP/2 streams)
- `wait_until`: `networkidle`
- `wait_ms`: 1200
- Residential proxy is almost mandatory; export `ILLUMINATI_PROXIES=...` before start.
- If you still see `anti_bot_http2_reset`, try `ILLUMINATI_DISABLE_HTTP2=1` before falling back to a paid unblocking service.

**Likely picks**
| Field | Method | Selector / heading |
|---|---|---|
| `name` | CSS | `h1` |
| `rating` | CSS | `section[class*="rating"] p` (verify via click-pick) |
| `cuisines` | CSS multi | `a[href*="cuisine"]` |
| `average_cost` | Section pick | "Cost for two" |
| `reviews` | CSS multi | `section[data-testid*="review-card"] p` |

Combine with **/map** first (`https://www.zomato.com/<city>`) to discover all
restaurant URLs, then /crawl to iterate.

---

## 3. Dominos — Menu + prices by store

**URL**: `https://www.dominos.co.in/menu` (and store-specific pages after
location selection).

**Caveats**
- Dominos uses a cookie wall / location picker. Use `wait_for_selector`
  on the menu list and inject location via `?store_id=` where supported.
- If the site forces location via dialog, scrape the public menu endpoint
  (`/api/menu` discovered via the Scrape page's **links** tab or via `/map`).

**Likely picks**
| Field | Method | Selector |
|---|---|---|
| `product_name` | CSS multi | `[data-testid="menu-item-name"]` |
| `price` | CSS multi | `[data-testid="menu-item-price"]` |
| `veg_flag` | CSS multi with `attr=src` | `img.veg-icon` |
| `description` | CSS multi | `[data-testid="menu-item-desc"]` |

Since all are `multi` with same length, they zip into clean rows — one product per row.

---

## 4. Yelp / TripAdvisor — Review aggregation

- Use **/search** with query `"<brand> site:yelp.com reviews"` or
  `"<brand> site:tripadvisor.com"` — scrapes top N results and returns MD per hit.
- From each MD, pick the "Reviews" section on the Scrape page.

---

## 5. Documentation hub — Vendor docs for LLM feeding

- `POST /api/crawl` with `url: https://docs.<vendor>.com`, `max_depth: 3`,
  `max_pages: 100`, `use_sitemap: true`.
- Export all pages' markdown as a single JSON.
- Feed that JSON to any RAG pipeline.

---

## 6. News / blog monitoring

- `POST /api/search` with `query: "<topic> last 24h"` → `scrape_results: true`.
- Download JSON; feed into summarizer.

---

## 7. Price-change watch on a single product page

- Add selectors `price` and `availability` on Scrape page.
- Hit **Extract** → **Download JSON**.
- Diff against yesterday's JSON (external script).

---

## Workflow summary

```
1. (optional)  /map   -> list all URLs in a site
2.            /scrape -> render one URL, see clean MD, pick fields
3.            /extract -> apply picks, get rows
4.            /export  -> download CSV/JSON/XLSX/MD
5. (optional) /crawl  -> apply the same pipeline over many URLs
6. (optional) /search -> discover + scrape across the whole web
```

## Tips

- Always **look at the Links tab** of /scrape — many JS-heavy sites expose a
  clean JSON endpoint there. Scraping that endpoint directly is 10× faster
  and more reliable than DOM scraping.
- **Click-pick** is the easiest selector tool for non-techs. Toggle it, click
  what you want, and a selector appears.
- If a site blocks you: enable proxy pool, raise `wait_ms`, use a
  `wait_for_selector`, or lower parallelism (`max_pages` in crawl).
- Caching is on by default — re-rendering the same URL within TTL is free.
  Toggle off in Render Options when testing extraction logic.
