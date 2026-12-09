import React, { useState } from 'react';
import { Search as SearchIcon, RefreshCw } from 'lucide-react';
import { api } from '../api';
import RenderOptions from '../components/RenderOptions';
import MarkdownPane from '../components/MarkdownPane';
import DownloadBar from '../components/DownloadBar';

export default function SearchPage({ notify }) {
  const [q, setQ] = useState('');
  const [limit, setLimit] = useState(5);
  const [scrapeResults, setScrapeResults] = useState(true);
  const [render, setRender] = useState({ wait_until: 'domcontentloaded', use_cache: true, timeout_ms: 20000, stealth: true });
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);

  const run = async () => {
    if (!q.trim()) { notify('Query required', 'error'); return; }
    setLoading(true); setData(null);
    try {
      const d = await api.search({ query: q.trim(), limit: +limit, scrape_results: scrapeResults, render });
      setData(d); setActive(0);
      notify(`Found ${d.total} results`);
    } catch (e) { notify(e.message || 'Search failed', 'error'); }
    finally { setLoading(false); }
  };

  const items = data?.items || [];

  return (
    <div className="space-y-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
        <div className="flex gap-2">
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="best pizza near me reviews"
            onKeyDown={e => e.key === 'Enter' && run()}
            className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100" />
          <button onClick={run} disabled={loading}
            className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold disabled:opacity-50">
            {loading ? <RefreshCw size={14} className="animate-spin" /> : <SearchIcon size={14} />} Search
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-4 text-xs">
          <label className="inline-flex items-center gap-2">
            <span className="text-slate-400 text-[10px] uppercase">Limit</span>
            <input type="number" value={limit} min={1} max={20} onChange={e => setLimit(+e.target.value)}
              className="w-20 bg-slate-950 border border-slate-800 rounded-lg px-2 py-1 text-slate-200" />
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={scrapeResults} onChange={e => setScrapeResults(e.target.checked)} className="accent-indigo-500" />
            <span className="text-slate-200">Scrape each result</span>
          </label>
        </div>
        <RenderOptions value={render} onChange={setRender} />
      </div>

      {items.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
          <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-2xl p-2 max-h-[70vh] overflow-auto">
            {items.map((it, i) => (
              <button key={i} onClick={() => setActive(i)}
                className={`w-full text-left px-3 py-2 rounded-lg mb-1 ${active === i ? 'bg-indigo-600/20 border border-indigo-500/40' : 'hover:bg-slate-800'}`}>
                <div className="text-[11px] font-bold text-slate-100 truncate">{it.title}</div>
                <div className="text-[10px] text-indigo-300 truncate">{it.url}</div>
                <div className="text-[10px] text-slate-400 line-clamp-2">{it.snippet}</div>
                {it.scrape_error && <div className="text-[10px] text-red-400 mt-1">⚠ {it.scrape_error}</div>}
              </button>
            ))}
          </div>
          <div className="lg:col-span-3 bg-slate-900 border border-slate-800 rounded-2xl p-3 space-y-2">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="text-xs font-bold text-white truncate">{items[active]?.title}</div>
              <DownloadBar
                rows={items.map(it => ({ title: it.title, url: it.url, snippet: it.snippet, markdown: it.markdown || '' }))}
                columns={['title', 'url', 'snippet', 'markdown']}
                filename="search_results" notify={notify} />
            </div>
            <MarkdownPane md={items[active]?.markdown || items[active]?.snippet} />
          </div>
        </div>
      )}
    </div>
  );
}
