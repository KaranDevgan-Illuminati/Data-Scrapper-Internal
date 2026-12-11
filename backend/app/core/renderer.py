"""
Playwright-based headless renderer.

Key functions:
- get_browser(engine)  -> singleton Chromium|Firefox|WebKit (async, per engine)
- render(url, opts)    -> {html, title, screenshot_path, final_url, links}

Anti-bot strategy:
- playwright-stealth patches navigator props
- Rotating UA list + realistic Accept-* headers
- Engine choice: chromium (fast) | firefox (bypasses Akamai JA3 more often) | webkit
- Optional --disable-http2 to work around ERR_HTTP2_PROTOCOL_ERROR resets
- Optional resource blocking (images/fonts/media) to reduce handshakes
- Retry loop with jittered backoff for transient network / RST errors
- Random mouse/scroll jitter
- Proxy pool via core.proxy

Hard limits (unfixable in stock Playwright):
- TLS JA3 fingerprint: still identifiable as Chromium even with stealth.
- For heavily-protected sites (Akamai, PerimeterX, DataDome, Kasada) you'll
  need residential proxies AND one of:
    patchright / rebrowser-playwright / undetected-chromedriver / a paid API.

Thread model:
- One asyncio Playwright instance reused across engines.
- Each engine keeps its own Browser singleton.
- Per-request a fresh BrowserContext is created (cookie/storage isolation).
"""
from __future__ import annotations
import asyncio
import os
import random
import uuid
from typing import Any, Dict, Optional
from urllib.parse import urljoin

# Prefer `patchright` (patched Playwright with better anti-bot evasion) when
# it's installed; otherwise fall back to vanilla playwright.  Both expose the
# same public API so the rest of this module is agnostic.
_USE_PATCHRIGHT = False
try:
    from patchright.async_api import (  # type: ignore
        async_playwright as _async_playwright_impl,
        Browser,
        Playwright,
        Error as PWError,
    )
    _USE_PATCHRIGHT = True
except Exception:
    from playwright.async_api import (
        async_playwright as _async_playwright_impl,
        Browser,
        Playwright,
        Error as PWError,
    )

# Expose the resolved factory under the historical name so existing
# `async_playwright()` call sites keep working.
async_playwright = _async_playwright_impl

try:
    from playwright_stealth import stealth_async  # type: ignore
    HAS_STEALTH = True
except Exception:
    HAS_STEALTH = False

from . import proxy as proxy_mod
from .logging_config import get_logger
from .tracing import traced

log = get_logger("renderer")

# Realistic desktop UAs. Firefox UA is used automatically when engine=firefox.
UA_POOL_CHROMIUM = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
]
UA_POOL_FIREFOX = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0",
]

SCREENSHOT_DIR = os.environ.get("ILLUMINATI_SCREENSHOT_DIR", "storage/screenshots")
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

# Env toggles
DISABLE_HTTP2 = os.environ.get("ILLUMINATI_DISABLE_HTTP2", "0") == "1"

# ---- Bot-wall detection ---- #
# Phrases + markers that strongly indicate the site served an anti-bot challenge
# instead of the real page.  Case-insensitive substring match on the HTML.
BOT_WALL_MARKERS = (
    "javascript is disabled",
    "enable javascript and cookies to continue",
    "please enable javascript",
    "please turn javascript on",
    "verify you are a human",
    "verify you are human",
    "verifying you are human",
    "verify that you're not a robot",
    "are you a robot",
    "checking your browser before accessing",
    "needs to review the security of your connection",
    "request unsuccessful. incapsula incident",
    "access denied",
    "pardon our interruption",
    "to continue, please type the characters below",
    "cf-browser-verification",
    "cf-challenge",
    "__cf_chl_",
    "/cdn-cgi/challenge-platform",
    "px-captcha",
    "_px3", "_pxhd",
    "datadome",
    "captcha-delivery.com",
    "perimeterx",
    "distil_r_captcha",
    "kasada",
    "queue-it",
)


def is_bot_wall(html: str, status: Optional[int] = None) -> bool:
    """Heuristic: did the server serve an anti-bot challenge page?"""
    if not html:
        return False
    if status in (401, 403, 429, 503) and len(html) < 20000:
        # Short page + hostile status -> highly suspicious.
        return True
    low = html.lower()
    # Short page containing any marker is almost always a wall.
    if len(low) < 60000 and any(m in low for m in BOT_WALL_MARKERS):
        return True
    # Even a long page: strong Cloudflare / DataDome / PX markers in <head>
    head = low[:8000]
    for strong in ("/cdn-cgi/challenge-platform", "captcha-delivery.com",
                   "px-captcha", "datadome", "cf-browser-verification",
                   "cf-challenge"):
        if strong in head:
            return True
    return False


# Init script applied to every page: patch common automation tells that
# `playwright-stealth` misses or applies inconsistently.  Cheap belt-and-braces.
_HARDEN_JS = r"""
() => {
  try {
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
  } catch (_) {}
  try {
    Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
  } catch (_) {}
  try {
    Object.defineProperty(navigator, 'plugins', {
      get: () => [1, 2, 3, 4, 5].map(() => ({})),
    });
  } catch (_) {}
  try {
    const origQuery = window.navigator.permissions && window.navigator.permissions.query;
    if (origQuery) {
      window.navigator.permissions.query = (p) =>
        p && p.name === 'notifications'
          ? Promise.resolve({ state: Notification.permission })
          : origQuery(p);
    }
  } catch (_) {}
  try {
    window.chrome = window.chrome || { runtime: {} };
  } catch (_) {}
  try {
    const getParameter = WebGLRenderingContext.prototype.getParameter;
    WebGLRenderingContext.prototype.getParameter = function (p) {
      if (p === 37445) return 'Intel Inc.';
      if (p === 37446) return 'Intel Iris OpenGL Engine';
      return getParameter.call(this, p);
    };
  } catch (_) {}
}
"""


class _LoopRuntime:
    """Per-event-loop Playwright & Browser singletons so background threads don't collide."""
    def __init__(self) -> None:
        self.pw: Optional[Playwright] = None
        self.browsers: Dict[str, Browser] = {}
        self.lock = asyncio.Lock()


_loop_runtimes: Dict[int, _LoopRuntime] = {}


def _get_rt() -> _LoopRuntime:
    loop = asyncio.get_running_loop()
    lid = id(loop)
    rt = _loop_runtimes.get(lid)
    if rt is None:
        rt = _LoopRuntime()
        _loop_runtimes[lid] = rt
    return rt


def _chromium_args() -> list[str]:
    args = [
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        # harden against trivial detection
        "--disable-features=IsolateOrigins,site-per-process,AutomationControlled",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    if DISABLE_HTTP2:
        args.append("--disable-http2")
    return args


async def get_browser(engine: str = "chromium") -> Browser:
    engine = (engine or "chromium").lower()
    if engine not in ("chromium", "firefox", "webkit"):
        engine = "chromium"
    rt = _get_rt()
    async with rt.lock:
        b = rt.browsers.get(engine)
        if b and b.is_connected():
            return b
        if rt.pw is None:
            rt.pw = await async_playwright().start()
            log.info("playwright runtime: %s",
                     "patchright (patched)" if _USE_PATCHRIGHT else "vanilla playwright")
        log.info("launching playwright %s (headless)", engine)
        launcher = getattr(rt.pw, engine)
        if engine == "chromium":
            browser = await launcher.launch(headless=True, args=_chromium_args())
        else:
            browser = await launcher.launch(headless=True)
        rt.browsers[engine] = browser
        log.info("%s ready", engine)
        return browser


async def shutdown_current_loop():
    """Close Playwright browsers and stop runtime bound to the current event loop."""
    loop = asyncio.get_running_loop()
    rt = _loop_runtimes.pop(id(loop), None)
    if not rt:
        return
    async with rt.lock:
        for name, b in list(rt.browsers.items()):
            try:
                await b.close()
            except Exception as e:
                log.warning("closing %s failed: %s", name, e)
        rt.browsers.clear()
        if rt.pw:
            try:
                await rt.pw.stop()
            except Exception:
                pass
        rt.pw = None


async def shutdown():
    await shutdown_current_loop()


# ------------------------- error classifier ------------------------- #

def classify_error(err: BaseException) -> Dict[str, str]:
    """Map Playwright / network errors to a kind + user-friendly hint."""
    s = str(err)
    low = s.lower()
    if "err_http2_protocol_error" in low:
        return {"kind": "anti_bot_http2_reset", "hint":
                "Server reset the HTTP/2 stream (Akamai/Cloudflare bot defense). "
                "Try engine='firefox', set ILLUMINATI_DISABLE_HTTP2=1, or use a residential proxy."}
    if "err_connection_reset" in low or "err_connection_closed" in low:
        return {"kind": "connection_reset", "hint":
                "TCP reset. Retry with backoff; consider a different proxy or engine='firefox'."}
    if "err_tunnel_connection_failed" in low or "err_proxy" in low:
        return {"kind": "proxy_failure", "hint":
                "Proxy connect failed. Check ILLUMINATI_PROXIES credentials / reachability."}
    if "timeout" in low and "goto" in low:
        return {"kind": "navigation_timeout", "hint":
                "Page did not reach wait_until state in time. "
                "Try wait_until='domcontentloaded' or raise timeout_ms."}
    if "net::err_name_not_resolved" in low:
        return {"kind": "dns", "hint": "DNS resolution failed. Check URL / network."}
    if "net::err_cert" in low or "err_ssl" in low:
        return {"kind": "tls", "hint": "TLS/cert mismatch. If intentional, add ignore_https_errors."}
    if "err_aborted" in low:
        return {"kind": "aborted", "hint": "Navigation aborted by the page/redirect. Try wait_until='domcontentloaded'."}
    if "err_too_many_redirects" in low:
        return {"kind": "redirect_loop", "hint": "Site is looping (often geofence/cookie wall). Try different UA/locale or proxy region."}
    if "bot_challenge" in low or "botwall" in low:
        return {"kind": "bot_challenge", "hint":
                "Site served an anti-bot challenge page (Cloudflare / DataDome / PerimeterX / Akamai). "
                "Try engine='firefox', a residential proxy, raise wait_ms to let the challenge JS complete, "
                "or install a patched runtime (patchright / rebrowser-playwright)."}
    return {"kind": "unknown", "hint": "Unclassified renderer error."}


# ------------------------- helpers ------------------------- #

_BLOCK_TYPES_DEFAULT = ("image", "font", "media", "stylesheet")


def _default_headers(ua: str) -> Dict[str, str]:
    """Emulate common browser headers that Akamai etc. check for."""
    if "Firefox" in ua:
        accept = "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
    else:
        accept = "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8"
    return {
        "Accept": accept,
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
    }


# ------------------------- main ------------------------- #

@traced("renderer")
async def render(url: str, opts: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """
    Render URL headless. Returns dict with html, title, final_url, links,
    screenshot_path, status, meta.

    opts (all optional):
      engine                : chromium (default) | firefox | webkit
      user_agent            : explicit UA; else rotates
      extra_http_headers    : dict merged into context headers
      wait_until            : load | domcontentloaded | networkidle (default)
      wait_for_selector     : CSS to wait for after goto
      wait_ms               : extra sleep after load
      timeout_ms            : navigation timeout (default 30000)
      stealth               : bool (default True)
      proxy                 : explicit override, else pool
      block_resources       : bool or list; True -> image/font/media/stylesheet
      retries               : int (default 2) -> total attempts = retries + 1
      retry_backoff_ms      : base backoff (default 1200), jittered exponential
      screenshot            : bool
      full_page_screenshot  : bool
    """
    opts = opts or {}
    engine = (opts.get("engine") or "chromium").lower()
    ua_pool = UA_POOL_FIREFOX if engine == "firefox" else UA_POOL_CHROMIUM
    ua = opts.get("user_agent") or random.choice(ua_pool)

    retries = int(opts.get("retries", 2))
    base_backoff = int(opts.get("retry_backoff_ms", 1200))

    last_err: Optional[BaseException] = None
    tried_firefox_fallback = False
    for attempt in range(retries + 1):
        proxy = proxy_mod.get_proxy(opts.get("proxy"))
        try:
            result = await _render_once(url, opts, engine, ua, proxy)
            # Post-render bot-wall check. If challenge detected and we started on
            # chromium, auto-fallback to firefox once (different TLS JA3).
            if is_bot_wall(result.get("html", ""), result.get("status")):
                log.warning("bot-wall detected url=%s engine=%s status=%s len=%d",
                            url, engine, result.get("status"), len(result.get("html") or ""))
                if engine == "chromium" and not tried_firefox_fallback and opts.get("auto_engine_fallback", True):
                    tried_firefox_fallback = True
                    engine = "firefox"
                    ua = opts.get("user_agent") or random.choice(UA_POOL_FIREFOX)
                    log.info("bot-wall: retrying with firefox engine")
                    await asyncio.sleep(0.5 + random.random())
                    continue
                info = {
                    "kind": "bot_challenge",
                    "hint": ("Site served an anti-bot challenge (JS-disabled stub / CAPTCHA). "
                             "Try engine='firefox', increase wait_ms (e.g. 5000-8000), supply a "
                             "residential proxy via ILLUMINATI_PROXIES, or deploy a patched runtime "
                             "(patchright / rebrowser-playwright)."),
                    "attempts": attempt + 1,
                    "engine": engine,
                    "url": url,
                    "status": result.get("status"),
                }
                raise RenderError("Anti-bot challenge page returned (bot_challenge)", info)
            return result
        except RenderError:
            raise
        except PWError as e:
            info = classify_error(e)
            last_err = e
            log.warning("render attempt %d/%d failed url=%s engine=%s kind=%s msg=%s",
                        attempt + 1, retries + 1, url, engine, info["kind"], str(e).splitlines()[0])
            # Don't retry on unrecoverable kinds
            if info["kind"] in ("dns", "tls", "redirect_loop", "proxy_failure") and attempt == 0:
                # still allow one retry with different proxy if pool available
                pass
            if attempt < retries:
                backoff = base_backoff * (2 ** attempt) + random.randint(0, 500)
                log.info("backing off %dms before retry", backoff)
                await asyncio.sleep(backoff / 1000)
                continue
            # Out of retries: raise rich error
            info["attempts"] = attempt + 1
            info["engine"] = engine
            info["url"] = url
            raise RenderError(str(e), info) from e

    # Should not reach here
    raise RenderError(str(last_err or "render failed"), {"kind": "unknown"})


class RenderError(Exception):
    """Render failure with classification metadata (surfaced to API client)."""
    def __init__(self, message: str, info: Dict[str, Any]):
        super().__init__(message)
        self.info = info

    def __str__(self) -> str:
        base = super().__str__().splitlines()[0]
        return f"{base}  [kind={self.info.get('kind')}, hint={self.info.get('hint')}]"


async def _render_once(url: str, opts: Dict[str, Any], engine: str, ua: str,
                       proxy: Optional[str]) -> Dict[str, Any]:
    pw_proxy = proxy_mod.playwright_proxy(proxy)
    browser = await get_browser(engine)

    extra_headers = _default_headers(ua)
    extra_headers.update(opts.get("extra_http_headers") or {})

    ctx_kwargs: Dict[str, Any] = {
        "user_agent": ua,
        "locale": "en-US",
        "timezone_id": "Asia/Kolkata",
        "viewport": {"width": 1366, "height": 850},
        "extra_http_headers": extra_headers,
        "ignore_https_errors": bool(opts.get("ignore_https_errors", False)),
    }
    if pw_proxy:
        ctx_kwargs["proxy"] = pw_proxy

    context = await browser.new_context(**ctx_kwargs)

    # Optional resource blocking (reduces bot fingerprint surface + speeds up)
    block = opts.get("block_resources")
    if block:
        types = list(_BLOCK_TYPES_DEFAULT) if block is True else list(block)
        async def _route(route):
            if route.request.resource_type in types:
                await route.abort()
            else:
                await route.continue_()
        await context.route("**/*", _route)

    page = await context.new_page()

    try:
        if opts.get("stealth", True) and HAS_STEALTH and engine == "chromium":
            try:
                await stealth_async(page)
            except Exception as e:
                log.warning("stealth patch failed: %s", e)
        # Always apply our own init script in addition to stealth.
        try:
            await context.add_init_script(_HARDEN_JS)
        except Exception as e:
            log.debug("harden init script failed: %s", e)

        wait_until = opts.get("wait_until", "networkidle")
        timeout = int(opts.get("timeout_ms", 30000))
        log.debug("goto %s engine=%s wait_until=%s timeout=%d proxy=%s block=%s",
                  url, engine, wait_until, timeout, bool(pw_proxy), bool(block))
        resp = await page.goto(url, wait_until=wait_until, timeout=timeout)
        log.info("rendered %s engine=%s status=%s", url, engine,
                 resp.status if resp else None)

        if opts.get("wait_for_selector"):
            try:
                await page.wait_for_selector(opts["wait_for_selector"], timeout=timeout)
            except Exception as e:
                log.warning("wait_for_selector %r failed: %s",
                            opts["wait_for_selector"], e)

        if opts.get("wait_ms"):
            await page.wait_for_timeout(int(opts["wait_ms"]))

        # human-ish jitter
        try:
            await page.mouse.move(random.randint(100, 900), random.randint(100, 500))
            await page.evaluate(
                "window.scrollTo(0, Math.min(document.body.scrollHeight/3, 800))"
            )
            await page.wait_for_timeout(random.randint(200, 600))
        except Exception:
            pass

        html = await page.content()
        title = await page.title()
        final_url = page.url

        hrefs = await page.eval_on_selector_all(
            "a[href]", "els => els.map(e => e.getAttribute('href'))"
        )
        links, seen = [], set()
        for h in hrefs or []:
            if not h or h.startswith("javascript:") or h.startswith("#"):
                continue
            abs_u = urljoin(final_url, h)
            if abs_u not in seen:
                seen.add(abs_u); links.append(abs_u)

        screenshot_path = ""
        if opts.get("screenshot"):
            fn = f"{uuid.uuid4().hex}.png"
            screenshot_path = os.path.join(SCREENSHOT_DIR, fn)
            await page.screenshot(
                path=screenshot_path,
                full_page=bool(opts.get("full_page_screenshot", False)),
            )

        return {
            "html": html,
            "title": title,
            "final_url": final_url,
            "links": links,
            "screenshot_path": screenshot_path,
            "status": resp.status if resp else None,
            "proxy_used": proxy or "",
            "ua_used": ua,
            "engine_used": engine,
        }
    finally:
        try:
            await context.close()
        except Exception:
            pass
