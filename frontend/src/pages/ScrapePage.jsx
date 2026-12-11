import React, { useState } from 'react';
import { Globe, Zap, RefreshCw } from 'lucide-react';
import { api } from '../api';
import RenderOptions from '../components/RenderOptions';
import ScrapeResultWorkspace from '../components/ScrapeResultWorkspace';

const DEFAULT_RENDER = {
  wait_until: 'networkidle', wait_ms: 500, timeout_ms: 30000,
  stealth: true, use_cache: true, screenshot: false, full_page_screenshot: false,
};

export default function ScrapePage({ notify }) {
  const [url, setUrl] = useState('');
  const [render, setRender] = useState(DEFAULT_RENDER);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);

  const run = async () => {
    if (!url.trim()) { notify('URL required', 'error'); return; }
    setLoading(true);
    setResult(null);
    try {
      const data = await api.scrape({
        url: url.trim(),
        render,
        formats: ['markdown', 'html', 'links'],
        only_main_content: true,
      });
      setResult(data);
      notify(`Scraped · ${data.sections.length} sections · ${data.links.length} links${data.cached ? ' (cached)' : ''}`);
    } catch (e) {
      notify(e.message || 'Scrape failed', 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Friendly stepper banner */}
      <div className="rounded-2xl p-4 flex flex-wrap items-center gap-3"
           style={{ background: '#ffffff', border: '1px solid #d7ecda' }}>
        {[
          { n: 1, t: 'Paste a URL',         d: 'Any web page you want data from.' },
          { n: 2, t: 'Auto-detect fields',   d: 'We find names, ratings, prices… you tick what you need.' },
          { n: 3, t: 'Download your table',  d: 'Clean CSV, Excel, JSON or Markdown — one row per item.' },
        ].map((s, i) => (
          <div key={s.n} className="flex items-center gap-2 min-w-[180px] flex-1">
            <div className="h-7 w-7 rounded-full flex items-center justify-center text-[11px] font-bold"
                 style={{ background: '#10b981', color: 'white' }}>{s.n}</div>
            <div className="leading-tight">
              <div className="text-xs font-semibold" style={{ color: '#0f172a' }}>{s.t}</div>
              <div className="text-[10px]" style={{ color: '#6b7280' }}>{s.d}</div>
            </div>
            {i < 2 && <div className="flex-1 h-px mx-1" style={{ background: '#d7ecda' }} />}
          </div>
        ))}
      </div>

      {/* URL bar */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
        <div className="flex gap-2">
          <div className="flex-1 relative">
            <Globe size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-indigo-400" />
            <input value={url} onChange={e => setUrl(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && run()}
              placeholder="https://www.swiggy.com/restaurants/..."
              className="w-full bg-slate-950 border border-slate-800 rounded-xl pl-9 pr-3 py-2.5 text-xs text-slate-100" />
          </div>
          <button onClick={run} disabled={loading}
            className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold">
            {loading ? <RefreshCw size={14} className="animate-spin" /> : <Zap size={14} />}
            {loading ? 'Rendering…' : 'Scrape'}
          </button>
        </div>
        <RenderOptions value={render} onChange={setRender} />
      </div>

      {!result && !loading && (
        <div className="bg-slate-900/60 border border-dashed border-slate-800 rounded-2xl p-12 text-center text-slate-500 text-sm">
          Enter a URL to render JS, strip boilerplate, and view the clean content.
        </div>
      )}

      {result && (
        <ScrapeResultWorkspace
          key={result.url}
          result={result}
          render={render}
          notify={notify}
          filenamePrefix="scrape_extract"
        />
      )}
    </div>
  );
}
