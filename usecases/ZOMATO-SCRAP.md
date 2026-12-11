# ZOMATO — UI Walkthrough

Scraping Zomato restaurant pages from the Illuminati webapp (`http://127.0.0.1:5173`).
Zomato is protected by **Akamai Bot Manager** — follow the render options below or the preview will stay blank.

---

## Before you open the app

Zomato bans Chromium's TLS fingerprint. Start the backend with these env vars once:

```bash
export ILLUMINATI_DISABLE_HTTP2=1
export ILLUMINATI_PROXIES="http://user:pass@residential-pool.example:8000"
./start.sh
```

Without a residential proxy, expect frequent `anti_bot_http2_reset` toasts.

---

## Use-case 1 · Scrape one restaurant (reviews + rating)

**Goal**: get a CSV of all visible reviews for one outlet.

1. Open the **Scrape** page in the left sidebar.
2. In the URL bar paste:
   ```
   https://www.zomato.com/ncr/bukhara-itc-maurya-diplomatic-enclave-new-delhi/reviews
   ```
3. Open the **Render Options** panel on the right and set:
   - **Browser engine** → `Firefox`
   - **Wait until** → `networkidle`
   - **Extra wait (ms)** → `1500`
   - **Wait for CSS selector** → `h1`
   - Toggle **Stealth** ON
   - Toggle **Auto-fallback to Firefox on bot-wall** ON
   - Toggle **Block images/fonts/css** ON
   - Toggle **Screenshot** ON (helpful proof-of-render)
4. Click **Scrape**. Wait for the preview to populate — if a red toast says `anti_bot_http2_reset`, click Scrape again (Firefox fallback engages on retry).
5. Switch the preview tab to **Markdown** to confirm you see the restaurant name + reviews.
6. In the left picker panel choose the **Click to pick** tab, toggle it ON. Preview flips to **HTML**. Click:
   - the big restaurant name at top → label it `restaurant_name`
   - the star rating widget → label it `rating`
   - one review text block → label it `review_text`, then tick **Multi** so it captures all siblings
   - a reviewer name → label it `reviewer`, tick **Multi**
7. Click **Extract →** at the bottom of the picker panel.
8. Rows appear in the bottom table: one row per review, with `restaurant_name` + `rating` repeated.
9. In the **Download** bar click **CSV** (or XLSX for Excel).

---

## Use-case 2 · Scrape with Page-sections picker (non-tech friendly)

Same URL as above. Instead of Click-pick:

1. After Scrape finishes, open the **Page sections** tab in the picker.
2. A checkbox tree appears — headings found on the page (`Overview`, `Cuisines`, `Average Cost for Two`, `More Info`, `Reviews`, …).
3. Tick the sections you care about (e.g. `Average Cost for Two`, `Cuisines`, `Reviews`).
4. Click **Extract →**. Each ticked section becomes one column in the row.
5. Download **MD** to get a clean markdown digest you can paste into an email.

---

## Use-case 3 · Auto-detect fields

1. Scrape the URL as in use-case 1.
2. Open the **Auto-detect** tab in the picker (sparkles icon).
3. The app suggests fields like `name`, `rating`, `address`, `cuisines`, `reviews`. Tick the ones you want.
4. **Extract →** then **Download JSON**.

Use this when you don't want to think about selectors at all.

---

## Use-case 4 · Discover every restaurant in a city (Map page)

1. Click **Map** in the sidebar.
2. URL field:
   ```
   https://www.zomato.com/bangalore
   ```
3. Set **Limit** → `200`, tick **Use sitemap**.
4. Click **Map**. A list of discovered Zomato restaurant URLs appears (couple hundred).
5. Use the **filter substring** box to narrow (e.g. type `koramangala`).
6. **Download CSV** — you now have a URL list to feed into Crawl.

Other city URLs that map well:
- `https://www.zomato.com/mumbai`
- `https://www.zomato.com/ncr`
- `https://www.zomato.com/hyderabad`

---

## Use-case 5 · Bulk-scrape a whole city (Crawl page)

1. Click **Crawl** in the sidebar.
2. URL:
   ```
   https://www.zomato.com/bangalore
   ```
3. Options:
   - **Max depth** → `2`
   - **Max pages** → `150`
   - **Same domain** → ON
   - **Use sitemap** → ON
   - **Include regex** (one line):
     ```
     /bangalore/[a-z0-9-]+$
     ```
   - **Exclude regex**:
     ```
     /photos
     /order
     /menu
     ```
4. Open **Render Options** and repeat the Firefox + networkidle + 1500 ms + Stealth config from use-case 1.
5. Click **Start crawl**. A job id appears.
6. Switch to the **Jobs** page to watch progress. Pages counter climbs live.
7. When status flips to **Completed**, the Crawl page shows a list of rendered pages. For each page you can click **View** to open it in Scrape (with cache already warm) and extract fields.
8. Bulk download: **Download JSON** on the crawl result → one JSON with markdown for every restaurant.

---

## Use-case 6 · Search across Zomato without knowing URLs

1. Click **Search**.
2. Query:
   ```
   best biryani bangalore site:zomato.com
   ```
3. Limit → `10`. Click **Search**.
4. Top 10 Zomato pages are already rendered as Markdown on the right pane — click the tabs to browse.
5. **Download JSON** to export all 10 with their MD bodies.

---

## Live URLs that render reliably from the UI

| Use it for | URL |
|---|---|
| Restaurant detail | `https://www.zomato.com/ncr/bukhara-itc-maurya-diplomatic-enclave-new-delhi` |
| Reviews tab | `https://www.zomato.com/ncr/bukhara-itc-maurya-diplomatic-enclave-new-delhi/reviews` |
| Delivery menu | `https://www.zomato.com/ncr/bukhara-itc-maurya-diplomatic-enclave-new-delhi/order` |
| Collection | `https://www.zomato.com/ncr/trending-this-week` |
| City landing | `https://www.zomato.com/bangalore` |
| Blog (no Akamai — perfect for first test) | `https://www.zomato.com/blog` |

Tip: **always try `https://www.zomato.com/blog` first** to confirm your pipeline works, before pointing it at restaurant pages.

---

## If the preview stays blank

| Toast / symptom | What to click |
|---|---|
| `anti_bot_http2_reset` | Render Options → set engine `Firefox`, keep **Auto-fallback** ON, and re-click Scrape |
| Preview shows only a loading skeleton | Render Options → bump **Extra wait (ms)** to `3000`, set **Wait for CSS selector** to `h1` |
| Redirect loop to `/location` | Add a residential proxy in your target country/city via `ILLUMINATI_PROXIES`, restart backend |
| Reviews missing | Render Options → turn OFF **Block images/fonts/css**, bump wait to `3000` so lazy-loaded reviews fire |
