# BLINKIT — UI Walkthrough

Scraping Blinkit (10-minute grocery, Zomato-owned) from the Illuminati webapp.
Biggest gotcha: Blinkit **refuses to render product grids without a location cookie**. You'll set that cookie once inside the Render Options.

---

## Before you open the app

1. Open Blinkit in Chrome once, pick "Bengaluru" (or any city) as your delivery location.
2. Open DevTools → Application → Cookies → copy the values of:
   - `gr_1_lat`
   - `gr_1_lon`
   - `gr_1_locality`
3. Keep them handy — you'll paste them into Render Options (see step 3 of use-case 1).

(For Bangalore you can just use `gr_1_lat=12.9716; gr_1_lon=77.5946; gr_1_locality=Bengaluru`.)

---

## Use-case 1 · Scrape a category grid (fresh vegetables)

1. **Scrape** page.
2. URL:
   ```
   https://blinkit.com/cn/fresh-vegetables/cid/1487/1489
   ```
3. Render Options:
   - **Browser engine** → `Chromium`
   - **Wait until** → `networkidle`
   - **Wait for CSS selector** → `[class*="Product__"]`
   - **Extra wait (ms)** → `2000`
   - Turn **Block images/fonts/css** OFF (grid uses image-triggered loading)
   - Open the **Extra headers / cookies** field (under Advanced inside Render Options) and paste:
     ```
     Cookie: gr_1_lat=12.9716; gr_1_lon=77.5946; gr_1_locality=Bengaluru
     ```
   - **Stealth** ON
4. Click **Scrape**. Preview should show a Markdown list of vegetables with prices.
5. Picker panel → **Click to pick** (toggle ON, preview → HTML). Click:
   - a product title → `product_name`, tick **Multi**
   - the price below it → `price`, tick **Multi**
   - the pack size (e.g. `1 kg`) → `pack_size`, tick **Multi**
   - the ADD button → `availability`, tick **Multi**
   - the product image → `image_url`, **Multi**, **Attribute** = `src`
6. **Extract →**. You get one row per product.
7. **Download XLSX**.

---

## Use-case 2 · Sections picker (fastest, non-technical)

Same URL, after scraping:

1. Picker → **Page sections** tab.
2. Each top-level Blinkit category heading (e.g. `Leafy Vegetables`, `Exotic Vegetables`) shows as a checkbox.
3. Tick the subcategories you want.
4. **Extract →** → **Download MD** for a readable product list.

---

## Use-case 3 · Auto-detect

1. Scrape the same URL with cookie set.
2. Picker → **Auto-detect**. The app proposes `product_name`, `price`, `pack_size`, `image`. Tick all.
3. **Extract →** → **Download CSV**.

---

## Use-case 4 · Map Blinkit's catalogue

1. **Map** page.
2. URL:
   ```
   https://blinkit.com
   ```
3. Limit `300`, tick **Use sitemap**.
4. Click **Map** — returns category URLs (`/cn/<name>/cid/<a>/<b>`) and product URLs (`/prn/<slug>/prid/<id>`).
5. Filter box: type `dairy` or `fruits` or `snacks` to narrow.
6. **Download CSV** → URL list ready for Crawl.

---

## Use-case 5 · Bulk-crawl all categories

1. **Crawl** page.
2. URL: `https://blinkit.com`
3. Options:
   - **Max depth** → `3`
   - **Max pages** → `300`
   - **Use sitemap** ON
   - **Include regex**:
     ```
     /cn/[a-z0-9-]+/cid/\d+/\d+$
     ```
   - **Exclude regex**:
     ```
     /prn/
     ```
4. Render Options → Chromium, networkidle, 1800 ms, Stealth, **same cookie** pasted under Extra headers.
5. **Start crawl**. Watch on **Jobs** page.
6. When done, **Download JSON** → one big JSON with markdown per category.

For a product-level crawl flip the include regex to `/prn/.*/prid/\d+$`.

---

## Use-case 6 · Price-tracking across cities

Repeat use-case 1 three times with three different cookies:

| City | `gr_1_lat` / `gr_1_lon` |
|---|---|
| Bengaluru | `12.9716` / `77.5946` |
| Mumbai | `19.0760` / `72.8777` |
| Delhi | `28.6139` / `77.2090` |

After each Scrape + Extract, click **Download CSV** with filename like `blinkit_veg_blr.csv`, `blinkit_veg_mum.csv`, etc. Load into Excel to compare prices side by side.

---

## Use-case 7 · Discover product pages via Search

1. **Search** page.
2. Query:
   ```
   amul butter 500g site:blinkit.com
   ```
3. Limit `10` → click **Search**.
4. Rendered MD for top 10 Blinkit hits appears in the right pane.
5. **Download JSON**.

---

## Live URLs that render reliably

| Use it for | URL |
|---|---|
| Vegetables grid | `https://blinkit.com/cn/fresh-vegetables/cid/1487/1489` |
| Fruits grid | `https://blinkit.com/cn/fresh-fruits/cid/1487/1503` |
| Dairy grid | `https://blinkit.com/cn/dairy-bread-eggs/cid/14/922` |
| Home (no cookie needed) | `https://blinkit.com` |
| About (no cookie, good first test) | `https://blinkit.com/about` |
| Partner | `https://blinkit.com/partner` |

**Use `https://blinkit.com/about` for your very first scrape** to validate the pipeline — no cookie gate, renders instantly.

---

## If the preview stays blank

| Symptom | Fix (in the UI) |
|---|---|
| Redirected to homepage | Extra headers → cookie missing or expired. Re-capture `gr_1_lat/lon/locality` from browser. |
| Grid never appears | Render Options → turn OFF **Block images/fonts/css**, raise **Extra wait** to `3000` |
| Some tiles missing | Blinkit lazy-loads on scroll — raise wait to `4000`, or enable **Full-page screenshot** which forces a scroll pass |
| CSS hashes changed (Click-pick selectors stop matching) | Re-run **Click to pick** — the selectors are regenerated from the current DOM |
