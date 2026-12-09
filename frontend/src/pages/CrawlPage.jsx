import React, { useEffect, useState } from 'react';
import { RefreshCw, Play } from 'lucide-react';
import { api } from '../api';
import RenderOptions from '../components/RenderOptions';
import DownloadBar from '../components/DownloadBar';

export default function CrawlPage({ notify }) {
  const [url, setUrl] = useState('');
  const [maxDepth, setMaxDepth] = useState(2);
  const [maxPages, setMaxPages] = useState(25);
  const [sameDomain, setSameDomain] = useState(true);
  const [useSitemap, setUseSitemap] = useState(true);
  const [include, setInclude] = useState('');
  const [exclude, setExclude] = useState('');
  const [render, setRender] = useState({
    wait_until: 'domcontentloaded', use_cache: true, stealth: true, timeout_ms: 20000,
  });
  const [jobId, setJobId] = useState(null);
  const [job, setJob] = useState(null);
  const [loading, setLoading] = useState(false);

  const start = async () => {
    if (!url.trim()) { notify('URL required', 'error'); return; }
    setLoading(true);
    try {
      const { job_id } = await api.startCrawl({
        url: url.trim(), max_depth: +maxDepth, max_pages: +maxPages,
        same_domain: sameDomain, use_sitemap: useSitemap,
        include_patterns: include.trim() ? include.split('\n').map(s => s.trim()).filter(Boolean) : [],
        exclude_patterns: exclude.trim() ? exclude.split('\n').map(s => s.trim()).filter(Boolean) : [],
        render,
      });
      setJobId(job_id); setJob(null);
      notify(`Crawl started · job ${job_id.slice(0,8)}`);
    } catch (e) { notify(e.message || 'Start failed', 'error'); }
    finally { setLoading(false); }
  };

  useEffect(() => {
    if (!jobId) return;
    let stop = false;
    const tick = async () => {
      try {
        const j = await api.getJob(jobId);
        if (stop) return;
        setJob(j);
        if (j.status === 'done' || j.status === 'error') return;
      } catch (e) { /* ignore transient */ }
      setTimeout(tick, 1200);
    };
    tick();
    return () => { stop = true; };
  }, [jobId]);

  const pages = job?.result?.pages || [];

  return (
    <div className="space-y-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
        <div className="flex gap-2">
          <input value={url} onChange={e => setUrl(e.target.value)} placeholder="https://docs.example.com/"
            className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100" />
          <button onClick={start} disabled={loading}
            className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold disabled:opacity-50">
            {loading ? <RefreshCw size={14} className="animate-spin" /> : <Play size={14} />} Start crawl
          </button>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <Num label="Max depth" value={maxDepth} onChange={setMaxDepth} min={0} max={5} />
          <Num label="Max pages" value={maxPages} onChange={setMaxPages} min={1} max={500} />
          <Chk label="Same domain" checked={sameDomain} onChange={setSameDomain} />
          <Chk label="Use sitemap" checked={useSitemap} onChange={setUseSitemap} />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <Area label="Include regex (one per line)" value={include} onChange={setInclude} />
          <Area label="Exclude regex (one per line)" value={exclude} onChange={setExclude} />
        </div>
        <RenderOptions value={render} onChange={setRender} />
      </div>

      {job && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-2 text-xs">
              <StatusDot status={job.status} />
              <span className="font-bold text-white">{job.status.toUpperCase()}</span>
              <span className="text-slate-500">{job.message}</span>
            </div>
            <div className="text-[10px] text-slate-500 font-mono">{job.id}</div>
          </div>
          <div className="h-2 bg-slate-800 rounded-full overflow-hidden">
            <div className="h-full bg-gradient-to-r from-indigo-600 to-violet-500 transition-all"
              style={{ width: `${(job.progress || 0) * 100}%` }} />
          </div>
          {job.error && <div className="text-xs text-red-400">{job.error}</div>}

          {pages.length > 0 && (
            <>
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-bold text-white">Pages · {pages.length}</h3>
                <DownloadBar
                  rows={pages.map(p => ({ url: p.url, title: p.title || '', markdown: p.markdown || '', error: p.error || '' }))}
                  columns={['url', 'title', 'markdown', 'error']}
                  filename="crawl_results" notify={notify} />
              </div>
              <div className="overflow-auto max-h-96 border border-slate-800 rounded-xl text-[11px]">
                <table className="w-full text-slate-300">
                  <thead className="bg-slate-950 sticky top-0">
                    <tr>
                      <th className="text-left px-2 py-1.5 border-b border-slate-800">URL</th>
                      <th className="text-left px-2 py-1.5 border-b border-slate-800">Title</th>
                      <th className="text-left px-2 py-1.5 border-b border-slate-800">MD size</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pages.map((p, i) => (
                      <tr key={i} className="hover:bg-slate-800/40 border-b border-slate-800/50">
                        <td className="px-2 py-1.5 truncate max-w-md"><a href={p.url} target="_blank" className="text-indigo-300" rel="noreferrer">{p.url}</a></td>
                        <td className="px-2 py-1.5 truncate max-w-xs">{p.title || <span className="text-red-400">{p.error}</span>}</td>
                        <td className="px-2 py-1.5">{p.markdown ? p.markdown.length : 0}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}

function Num({ label, value, onChange, ...rest }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[10px] uppercase tracking-wider text-slate-500 font-bold">{label}</span>
      <input type="number" value={value} onChange={e => onChange(+e.target.value)}
        className="bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-slate-200" {...rest} />
    </label>
  );
}
function Chk({ label, checked, onChange }) {
  return (
    <label className="flex items-center gap-2 cursor-pointer mt-5">
      <input type="checkbox" checked={!!checked} onChange={e => onChange(e.target.checked)} className="accent-indigo-500" />
      <span className="text-slate-200">{label}</span>
    </label>
  );
}
function Area({ label, value, onChange }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[10px] uppercase tracking-wider text-slate-500 font-bold">{label}</span>
      <textarea value={value} onChange={e => onChange(e.target.value)} rows={2}
        className="bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-slate-200 font-mono text-[11px]" />
    </label>
  );
}
function StatusDot({ status }) {
  const c = status === 'done' ? 'bg-emerald-500' : status === 'error' ? 'bg-red-500'
    : status === 'running' ? 'bg-amber-400 animate-pulse' : 'bg-slate-500';
  return <span className={`h-2 w-2 rounded-full ${c}`} />;
}
