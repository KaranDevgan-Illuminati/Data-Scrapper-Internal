import React from 'react';
import { Settings2 } from 'lucide-react';

/**
 * Compact render-options editor. Shared by Scrape/Crawl/Search pages.
 */
export default function RenderOptions({ value, onChange }) {
  const v = value || {};
  const set = (k, x) => onChange({ ...v, [k]: x });
  return (
    <details className="group bg-slate-900 border border-slate-800 rounded-xl">
      <summary className="list-none cursor-pointer px-4 py-2.5 flex items-center gap-2 text-xs font-bold text-slate-300">
        <Settings2 size={14} className="text-indigo-400" />
        Render & Anti-bot Options
        <span className="ml-auto text-[10px] text-slate-500 group-open:hidden">click to expand</span>
      </summary>
      <div className="p-4 pt-1 grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
        <Field label="Browser engine">
          <select value={v.engine || 'chromium'} onChange={e => set('engine', e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-slate-200">
            <option value="chromium">chromium (fast)</option>
            <option value="firefox">firefox (bypasses many Akamai/Cloudflare JA3 checks)</option>
            <option value="webkit">webkit (safari-ish)</option>
          </select>
        </Field>
        <Field label="Retries on failure">
          <input type="number" min={0} max={5} value={v.retries ?? 2}
            onChange={e => set('retries', +e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-slate-200" />
        </Field>
        <Field label="Wait until">
          <select value={v.wait_until || 'networkidle'} onChange={e => set('wait_until', e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-slate-200">
            <option value="load">load</option>
            <option value="domcontentloaded">domcontentloaded</option>
            <option value="networkidle">networkidle</option>
          </select>
        </Field>
        <Field label="Wait for CSS selector (optional)">
          <input value={v.wait_for_selector || ''} onChange={e => set('wait_for_selector', e.target.value)}
            placeholder=".reviews, #main"
            className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-slate-200" />
        </Field>
        <Field label="Extra wait (ms)">
          <input type="number" value={v.wait_ms ?? 0} onChange={e => set('wait_ms', +e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-slate-200" />
        </Field>
        <Field label="Timeout (ms)">
          <input type="number" value={v.timeout_ms ?? 30000} onChange={e => set('timeout_ms', +e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-slate-200" />
        </Field>
        <Field label="User agent (blank = rotate)">
          <input value={v.user_agent || ''} onChange={e => set('user_agent', e.target.value || null)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-slate-200" />
        </Field>
        <Field label="Proxy URL override (blank = pool)">
          <input value={v.proxy || ''} onChange={e => set('proxy', e.target.value || null)}
            placeholder="http://user:pass@host:port"
            className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-slate-200" />
        </Field>
        <div className="flex flex-wrap gap-3 sm:col-span-2 pt-1">
          <Toggle label="Stealth" checked={v.stealth ?? true} onChange={x => set('stealth', x)} />
          <Toggle label="Auto-fallback to Firefox on bot-wall"
            checked={v.auto_engine_fallback ?? true}
            onChange={x => set('auto_engine_fallback', x)} />
          <Toggle label="Use cache" checked={v.use_cache ?? true} onChange={x => set('use_cache', x)} />
          <Toggle label="Block images/fonts/css" checked={v.block_resources ?? false}
            onChange={x => set('block_resources', x)} />
          <Toggle label="Ignore HTTPS errors" checked={v.ignore_https_errors ?? false}
            onChange={x => set('ignore_https_errors', x)} />
          <Toggle label="Screenshot" checked={v.screenshot ?? false} onChange={x => set('screenshot', x)} />
          <Toggle label="Full-page" checked={v.full_page_screenshot ?? false}
            onChange={x => set('full_page_screenshot', x)} />
        </div>
        <div className="sm:col-span-2 text-[10px] text-slate-500 leading-relaxed bg-slate-950/40 border border-slate-800 rounded-lg p-2">
          <b className="text-slate-400">Blocked by anti-bot?</b> If you see “JavaScript is disabled / verify you are not a robot”
          that is a <b>challenge page</b>, not real JS being off. The backend auto-retries once with <b>firefox</b>
          (different TLS JA3). If still blocked: raise <b>Extra wait</b> to <code className="text-amber-300">5000–8000ms</code>,
          set <code className="text-amber-300">ILLUMINATI_DISABLE_HTTP2=1</code>, or supply a residential proxy via
          <code className="text-amber-300">ILLUMINATI_PROXIES</code>. For heavy walls (Akamai/DataDome
          on Zomato/Amazon/G2) install <code className="text-amber-300">patchright</code> or
          <code className="text-amber-300">rebrowser-playwright</code>.
        </div>
      </div>
    </details>
  );
}

function Field({ label, children }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[10px] uppercase tracking-wider text-slate-500 font-bold">{label}</span>
      {children}
    </label>
  );
}

function Toggle({ label, checked, onChange }) {
  return (
    <label className="inline-flex items-center gap-2 cursor-pointer">
      <input type="checkbox" checked={!!checked} onChange={e => onChange(e.target.checked)}
        className="accent-indigo-500" />
      <span className="text-slate-300">{label}</span>
    </label>
  );
}
