# DOMINOS — UI Walkthrough

Scraping Dominos India (`dominos.co.in`) from the Illuminati webapp.
Dominos is the **easiest of the five** — Cloudflare lite, no hard location gate on public menu pages, Chromium is fine.

---

## Before you open the app

No special env vars needed. Just:

```bash
./start.sh
```

Proxy is optional unless you're running many crawls in parallel.

---

## Use-case 1 · Scrape the full menu

1. Open the **Scrape** page.
2. URL:
   ```
   https://pizza.dominos.co.in/menu
   ```
3. Render Options:
   - **Browser engine** → `Chromium`
   - **Wait until** → `networkidle`
   - **Wait for CSS selector** → `h3` (menu item titles)
   - **Extra wait (ms)** → `1500`
   - **Stealth** ON, **Block images/fonts/css** ON
4. Click **Scrape**. Preview shows the full pizza + sides menu as clean Markdown.
5. Picker panel → **Click to pick** (toggle ON). Click on:
   - a pizza name → `product_name`, tick **Multi**
   - the price below it → `price`, tick **Multi**
   - the description paragraph → `description`, tick **Multi**
   - the small veg/non-veg icon → `veg_icon`, tick **Multi**, set **Attribute** = `src`
6. Click **Extract →**. Table shows one row per menu item.
7. **Download CSV** or **XLSX**.

Derived field tip: open the CSV in Excel → add a `veg` column with formula `=IF(ISNUMBER(SEARCH("veg.png",D2)),"Yes","No")`.

---

## Use-case 2 · Sections picker (dead simple)

1. Scrape the same URL.
2. Picker → **Page sections** — the heading tree shows `Pizza`, `Sides`, `Pasta`, `Desserts`, `Beverages`.
3. Tick only the categories you want (e.g. `Pizza` + `Sides`).
4. **Extract →** → **Download MD** for a tidy menu digest.

---

## Use-case 3 · Auto-detect

1. Scrape the same URL.
2. Picker → **Auto-detect**. Suggestions: `product_name`, `price`, `description`. Tick all.
3. **Extract →** → **Download JSON**.

---

## Use-case 4 · Offers page

1. Scrape page → URL:
   ```
   https://www.dominos.co.in/offers
   ```
2. Same render options as use-case 1.
3. Picker → **Click to pick**:
   - offer title → `offer_name`, **Multi**
   - offer description / code → `offer_details`, **Multi**
   - offer image → `banner`, **Multi**, attr `src`
4. **Extract →** → **Download XLSX**.

Run this daily to track promo changes.

---

## Use-case 5 · Store locator → nationwide store list

1. **Scrape** page, URL:
   ```
   https://www.dominos.co.in/store-locator
   ```
2. Render as usual.
3. Picker → **Advanced (CSS)** tab (fastest here because every store is a plain `<a>`):
   - CSS `a[href*="/store-locator/"]` · label `store_url` · Attribute `href` · Multi ON
   - CSS `a[href*="/store-locator/"]` · label `store_label` · Multi ON
4. **Extract →**. Download CSV — you now have every store's URL + display name.
5. Feed that CSV's URLs into the **Crawl** page (use-case 6) to render each store page and pull address + phone.

---

## Use-case 6 · Bulk-crawl offers + menu + stores

1. **Crawl** page.
2. URL: `https://www.dominos.co.in`
3. Options:
   - **Max depth** → `2`
   - **Max pages** → `80`
   - **Same domain** ON, **Use sitemap** ON
   - **Include regex**:
     ```
     /menu
     /offers
     /store-locator/[a-z0-9-]+
     ```
   - **Exclude regex**:
     ```
     /cart
     /login
     /account
     ```
4. Render Options: Chromium, networkidle, 1500 ms, Stealth.
5. **Start crawl**. Track on **Jobs**.
6. When done → **Download JSON** for the full bundle, or click **View** on any row to open it on the Scrape page with cache warm.

---

## Use-case 7 · Discover coupon posts with Search

1. **Search** page.
2. Query:
   ```
   dominos india coupon december 2026
   ```
3. Limit `10` → **Search**. Top results (blogs + Dominos pages) render as MD on the right.
4. Browse the tabs; **Download JSON** for a consolidated dump.

---

## Use-case 8 · Watch the `links` tab for the JSON menu endpoint

After any Scrape of `pizza.dominos.co.in/menu`:

1. Switch the preview from **Markdown** → **Links**.
2. Scan for URLs like `/api/menu` or similar JSON endpoints.
3. If found, open a new Scrape of that JSON URL directly — you'll get a structured dump that beats DOM scraping.

This "look at the Links tab" habit saves hours on JS-heavy sites.

---

## Live URLs that render reliably

| Use it for | URL |
|---|---|
| Menu | `https://pizza.dominos.co.in/menu` |
| Offers | `https://www.dominos.co.in/offers` |
| Store locator index | `https://www.dominos.co.in/store-locator` |
| Home | `https://www.dominos.co.in` |
| Careers (no gate, perfect first test) | `https://www.dominos.co.in/careers` |
| Franchise | `https://www.dominos.co.in/franchise` |

**Smoke-test with `https://www.dominos.co.in/careers`** before anything else.

---

## If the preview stays blank

| Symptom | Fix (in the UI) |
|---|---|
| Cookie-wall banner covers menu | Render Options → set **Wait for CSS selector** to `h3` or a menu item class — the cleaner strips the overlay |
| Store-picker modal blocks content | Render Options → set **Wait for CSS selector** to `h3`; the backend's boilerplate stripper removes modal overlays automatically |
| Prices show as `₹--` | Prices arrive from an XHR — raise **Extra wait** to `3000`; or scrape the JSON endpoint from the **Links** tab (use-case 8) |
| 403 during Crawl | Lower **Max pages** per batch, enable Stealth, add a proxy via `ILLUMINATI_PROXIES` |
