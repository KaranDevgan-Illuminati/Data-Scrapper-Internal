import React, { useState } from 'react';
import { Map, Search, RefreshCw } from 'lucide-react';
import { api } from '../api';
import DownloadBar from '../components/DownloadBar';

export default function MapPage({ notify }) {
  const [url, setUrl] = useState('');
  const [subs, setSubs] = useState(false);
  const [limit, setLimit] = useState(500);
  const [search, setSearch] = useState('');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);

  const run = async () => {
    if (!url.trim()) { notify('URL required', 'error'); return; }
    setLoading(true); setData(null);
    try {
      const d = await api.map({ url: url.trim(), include_subdomains: subs, limit: +limit, search: search || null });
      setData(d);
      notify(`Mapped ${d.total} URLs · sitemap=${d.sources.sitemap} robots=${d.sources.robots} html=${d.sources.html}`);
    } catch (e) { notify(e.message || 'Map failed', 'error'); }
    finally { setLoading(false); }
  };

  return (
    <div className="space-y-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
        <div className="flex gap-2">
          <input value={url} onChange={e => setUrl(e.target.value)} placeholder="https://example.com"
            onKeyDown={e => e.key === 'Enter' && run()}
            className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100" />
          <button onClick={run} disabled={loading}
            className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold disabled:opacity-50">
            {loading ? <RefreshCw size={14} className="animate-spin" /> : <Map size={14} />} Map
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-4 text-xs">
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={subs} onChange={e => setSubs(e.target.checked)} className="accent-indigo-500" />
            <span className="text-slate-200">Include subdomains</span>
          </label>
          <label className="inline-flex items-center gap-2">
            <span className="text-slate-400 text-[10px] uppercase">Limit</span>
            <input type="number" value={limit} onChange={e => setLimit(+e.target.value)} min={1} max={5000}
              className="w-24 bg-slate-950 border border-slate-800 rounded-lg px-2 py-1 text-slate-200" />
          </label>
          <label className="inline-flex items-center gap-2 flex-1">
            <Search size={12} className="text-slate-500" />
            <input value={search} onChange={e => setSearch(e.target.value)} placeholder="filter substring…"
              className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-2 py-1 text-slate-200" />
          </label>
        </div>
      </div>

      {data && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h3 className="text-xs font-bold text-white">{data.total} URLs discovered</h3>
            <DownloadBar rows={data.urls.map(u => ({ url: u }))} columns={['url']}
              filename="site_map" notify={notify} />
          </div>
          <div className="overflow-auto max-h-[60vh] border border-slate-800 rounded-xl font-mono text-[11px]">
            {data.urls.map((u, i) => (
              <a key={i} href={u} target="_blank" rel="noreferrer"
                className="block px-3 py-1 hover:bg-slate-800 text-indigo-300 truncate border-b border-slate-800/60">
                {u}
              </a>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
