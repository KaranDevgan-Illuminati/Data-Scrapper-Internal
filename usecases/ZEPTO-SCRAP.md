# ZEPTO — UI Walkthrough

Scraping Zepto (10-minute grocery) from the Illuminati webapp.
Zepto sits behind **Cloudflare + a hard `storeId` location cookie**. Set that cookie once in Render Options and the rest is straightforward.

---

## Before you open the app

1. Open `https://www.zeptonow.com` in Chrome, let it detect/accept your location.
2. DevTools → Application → Cookies → copy the value of `storeId` (long UUID).
3. Also note `city` if present.
4. Keep them handy — you'll paste them into Render Options (step 3 of use-case 1).

Backend start:
```bash
./start.sh
```
Proxy optional but helpful for heavy crawling.

---

## Use-case 1 · Scrape a category grid (fruits + vegetables)

1. Open the **Scrape** page.
2. URL:
   ```
   https://www.zeptonow.com/cn/fruits-vegetables/cid/64374191-9680-4a35-b141-9b56a2f23d9d/scid/74964f36-c230-46b6-8ea9-da99d7cf2d4f
   ```
3. Render Options:
   - **Browser engine** → `Chromium`
   - **Wait until** → `networkidle`
   - **Wait for CSS selector** → `a[href^="/pn/"]`
   - **Extra wait (ms)** → `2500`
   - Turn **Block images/fonts/css** OFF (Zepto renders tiles via image IntersectionObserver)
   - Extra headers field:
     ```
     Cookie: storeId=<your-uuid>; city=Bengaluru
     ```
   - **Stealth** ON
4. Click **Scrape**. Preview shows the product grid as Markdown.
5. Picker panel → **Click to pick** (toggle ON, preview → HTML). Click:
   - product title → `product_name`, tick **Multi**
   - MRP (strikethrough) → `mrp`, tick **Multi**
   - selling price (big) → `selling_price`, tick **Multi**
   - pack size → `pack_size`, tick **Multi**
   - product image → `image_url`, **Multi**, Attribute `src`
   - the whole product card link → `product_url`, **Multi**, Attribute `href`
6. **Extract →**. Table = one row per SKU.
7. **Download XLSX**.

---

## Use-case 2 · Sections picker

Same URL, after scraping:

1. Picker → **Page sections**.
2. Tick the sub-category headings you want (`Fresh Fruits`, `Daily Vegetables`, `Exotic Vegetables`, …).
3. **Extract →** → **Download MD** for a readable catalogue.

---

## Use-case 3 · Auto-detect

1. Scrape same URL.
2. Picker → **Auto-detect**. Expect suggestions: `name`, `price`, `mrp`, `pack_size`, `image`.
3. Tick all → **Extract →** → **Download JSON**.

---

## Use-case 4 · Product detail page

1. From a Scrape row in use-case 1, copy any `product_url`.
2. Open a new **Scrape**, URL example:
   ```
   https://www.zeptonow.com/pn/amul-taaza-toned-fresh-milk/pvid/0cc7dcc5-1bfb-4be2-937e-4a1a1c6d9ad0
   ```
3. Same render options + same `storeId` cookie.
4. Picker → **Click to pick**:
   - `h1` title → `name`
   - selling price → `price`
   - MRP → `mrp`
   - highlights bullets → `highlights`, tick **Multi**
   - gallery images → `images`, **Multi**, attr `src`
5. **Extract →** → **Download JSON**.

---

## Use-case 5 · Map the catalogue

1. **Map** page.
2. URL:
   ```
   https://www.zeptonow.com
   ```
3. Limit `300`, tick **Use sitemap**, click **Map**.
4. Returns category (`/cn/…/cid/…/scid/…`) and product (`/pn/…/pvid/…`) URLs.
5. Filter box: `fruits`, `dairy`, etc.
6. **Download CSV**.

---

## Use-case 6 · Bulk-crawl all categories

1. **Crawl** page.
2. URL: `https://www.zeptonow.com`
3. Options:
   - **Max depth** → `3`
   - **Max pages** → `250`
   - **Use sitemap** ON
   - **Include regex**:
     ```
     /cn/[^/]+/cid/[0-9a-f-]+/scid/[0-9a-f-]+$
     ```
   - **Exclude regex**:
     ```
     /checkout
     /account
     /orders
     ```
4. Render Options → Chromium + networkidle + 2000 ms + Stealth + same `storeId` cookie in Extra headers.
5. **Start crawl**, track on **Jobs**.
6. When done → **Download JSON**.

For product-page crawl flip include regex to `/pn/.*/pvid/[0-9a-f-]+$`.

---

## Use-case 7 · Cross-platform price compare (Zepto vs Blinkit vs Instamart)

A real daily workflow for a non-tech buyer:

1. In **Scrape**, run use-case 1 on Zepto → **Download CSV** as `zepto_veg.csv`.
2. Open `BLINKIT-SCRAP.md` use-case 1 → same category → **Download CSV** as `blinkit_veg.csv`.
3. Open `SWIGGY-SCRAP.md` use-case 4 (Instamart) → same category → **Download CSV** as `instamart_veg.csv`.
4. In Excel, VLOOKUP all three on `(product_name, pack_size)` → side-by-side price columns.

---

## Use-case 8 · Discover SKUs via Search

1. **Search** page.
2. Query:
   ```
   amul taaza milk 1l site:zeptonow.com
   ```
3. Limit `10` → **Search**.
4. Right pane shows rendered MD per hit.
5. **Download JSON**.

---

## Live URLs that render reliably

| Use it for | URL |
|---|---|
| Fruits + Veg category | `https://www.zeptonow.com/cn/fruits-vegetables/cid/64374191-9680-4a35-b141-9b56a2f23d9d/scid/74964f36-c230-46b6-8ea9-da99d7cf2d4f` |
| Home | `https://www.zeptonow.com` |
| About (no cookie needed) | `https://www.zeptonow.com/about-us` |
| Careers (great first test, no gate) | `https://www.zeptonow.com/careers` |
| Blog | `https://blog.zeptonow.com` |
| Zepto Cafe | `https://www.zeptonow.com/zepto-cafe` |

**Smoke-test with `https://blog.zeptonow.com`** first — no Cloudflare gate, no cookie needed, instant render.

---

## If the preview stays blank

| Symptom | Fix (in the UI) |
|---|---|
| Redirected to `/select-location` | `storeId` cookie expired — re-capture it from your browser and paste into Render Options → Extra headers |
| Grid appears empty but page loaded | Render Options → turn OFF **Block images/fonts/css**, raise **Extra wait** to `3500` |
| Click-pick selectors stop matching next day | Zepto uses hashed Tailwind classes — re-run **Click to pick** to regenerate selectors; prefer stable patterns like `a[href^="/pn/"]` in **Advanced (CSS)** tab |
| 403 Cloudflare toast | Add a residential proxy via `ILLUMINATI_PROXIES`, restart backend, reduce crawl **Max pages** |
| Only MRP visible, no discounted price | In Click-pick, pick both the strikethrough element (→ `mrp`) **and** the larger price element (→ `selling_price`) separately — they are siblings, not nested |
