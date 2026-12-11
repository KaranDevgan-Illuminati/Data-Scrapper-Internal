# SWIGGY — UI Walkthrough

Scraping Swiggy (food delivery + Instamart grocery) from the Illuminati webapp.
Like Zomato, Swiggy sits behind **Akamai** — Firefox engine + residential proxy strongly recommended.

---

## Before you open the app

```bash
export ILLUMINATI_DISABLE_HTTP2=1
export ILLUMINATI_PROXIES="http://user:pass@residential:8000"
./start.sh
```

Swiggy also forces a **location cookie** — your proxy's exit IP should sit in the target city (Bangalore IP for a Bangalore outlet) or Swiggy will redirect you to the home page.

---

## Use-case 1 · Scrape one restaurant's menu

1. Open the **Scrape** page.
2. URL:
   ```
   https://www.swiggy.com/city/bangalore/meghana-foods-residency-road-shanthala-nagar-rest17892
   ```
3. Render Options:
   - **Browser engine** → `Firefox`
   - **Wait until** → `networkidle`
   - **Wait for CSS selector** → `[data-testid="restaurant-name"]`
   - **Extra wait (ms)** → `1200`
   - **Stealth** ON, **Auto-fallback to Firefox** ON, **Block images/fonts/css** ON
4. Click **Scrape**. The preview shows the clean restaurant MD.
5. Picker panel → **Click to pick** (toggle ON, preview flips to HTML). Click:
   - restaurant name → `restaurant_name`
   - star rating → `rating`
   - one dish title → `dish_name`, tick **Multi**
   - the price next to it → `dish_price`, tick **Multi**
   - the dish description paragraph → `dish_desc`, tick **Multi**
6. **Extract →**. Table = one row per dish.
7. Download bar → **XLSX** for spreadsheet, or **JSON** for scripts.

---

## Use-case 2 · Grab reviews with the Sections picker

Same URL works. After scraping:

1. Picker panel → **Page sections** tab.
2. Tick `Top Reviews` (or whatever the review heading renders as — the tree shows live headings).
3. **Extract →** → **Download MD**.

Good for a quick sanity email: "here's what people say about this outlet".

---

## Use-case 3 · Auto-detect

1. Scrape the same URL.
2. Picker panel → **Auto-detect** tab (sparkles).
3. Suggestions typically include `restaurant_name`, `rating`, `menu_items`, `prices`. Tick them all.
4. **Extract →** → **Download CSV**.

---

## Use-case 4 · Instamart grocery catalogue

1. Scrape page, URL:
   ```
   https://www.swiggy.com/instamart/category-listing?categoryName=Fruits%20%26%20Vegetables
   ```
2. Render Options: Firefox, `networkidle`, **Extra wait** `2000`, turn **Block images/fonts/css** OFF (the grid relies on IntersectionObserver with images).
3. Click **Scrape**.
4. Picker → **Click to pick**. Click on a product tile. Then:
   - product title → `product_name`, tick **Multi**
   - price → `price`, tick **Multi**
   - pack size (e.g. `500 g`) → `pack_size`, tick **Multi**
   - image → `image_url`, tick **Multi**, set **Attribute** = `src`
5. **Extract →**. Rows zip, one product per row.
6. **Download XLSX**.

Change the `categoryName=` query param to scrape other Instamart categories (e.g. `Dairy%20%26%20Breakfast`, `Snacks%20%26%20Munchies`).

---

## Use-case 5 · Map all restaurants in a city

1. **Map** page.
2. URL:
   ```
   https://www.swiggy.com/city/bangalore
   ```
3. Limit `300`, tick **Use sitemap**, click **Map**.
4. Filter the result list with the substring box (e.g. `koramangala`, `indiranagar`).
5. **Download CSV** to get a URL list.

Also works: `https://www.swiggy.com/city/mumbai`, `https://www.swiggy.com/city/hyderabad`.

---

## Use-case 6 · Bulk-crawl a city

1. **Crawl** page.
2. URL: `https://www.swiggy.com/city/bangalore`
3. Options:
   - **Max depth** → `2`
   - **Max pages** → `200`
   - **Use sitemap** ON
   - **Include regex**:
     ```
     /city/bangalore/[^/]+-rest\d+$
     ```
   - **Exclude regex**:
     ```
     /offers
     /search
     ```
4. Render Options → Firefox, networkidle, 1200 ms, Stealth.
5. **Start crawl**. Track on **Jobs** page.
6. When done, **Download JSON** for the bulk markdown dump, or open any page via **View** → it re-opens on the Scrape page with the cached render, so you can run **Extract** on a single URL.

---

## Use-case 7 · Discover brand presence via Search

1. **Search** page.
2. Query:
   ```
   biryani bangalore site:swiggy.com
   ```
3. Limit `10` → click **Search**.
4. Right pane shows rendered MD tabs for the top 10 Swiggy hits.
5. **Download JSON**.

---

## Live URLs that work reliably

| Use it for | URL |
|---|---|
| Restaurant | `https://www.swiggy.com/city/bangalore/meghana-foods-residency-road-shanthala-nagar-rest17892` |
| City index | `https://www.swiggy.com/city/bangalore` |
| Instamart category | `https://www.swiggy.com/instamart/category-listing?categoryName=Fruits%20%26%20Vegetables` |
| Collection | `https://www.swiggy.com/collections/83649` |
| Corporate (no bot gate) | `https://www.swiggy.com/corporate/` |
| Careers (no bot gate, great first test) | `https://careers.swiggy.com` |

**Always smoke-test with `careers.swiggy.com` first** — if that doesn't render, something else is wrong (network, proxy, backend).

---

## If the preview stays blank

| Symptom | Fix (in the UI) |
|---|---|
| Redirected to swiggy.com homepage | Your proxy exit IP is in the wrong city. Pick a proxy in the target city. |
| `anti_bot_http2_reset` toast | Render Options → engine `Firefox`, keep **Auto-fallback** ON, Scrape again |
| Empty menu list | Render Options → turn OFF **Block images/fonts/css**, bump **Extra wait** to `3000`, set **Wait for CSS selector** to `[data-testid="normal-dish-item"]` |
| Only partial dishes | Render Options → enable **Screenshot + Full-page** and also raise wait — Swiggy menus lazy-load on scroll |
