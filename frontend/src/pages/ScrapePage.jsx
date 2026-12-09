import React, { useMemo, useState } from 'react';
import { Globe, Zap, RefreshCw, Image as ImageIcon, FileCode2, Link2, ListTree, MousePointerClick } from 'lucide-react';
import { api } from '../api';
import RenderOptions from '../components/RenderOptions';
import MarkdownPane from '../components/MarkdownPane';
import SectionPicker from '../components/SectionPicker';
import SelectorPicker from '../components/SelectorPicker';
import ClickPickFrame from '../components/ClickPickFrame';
import DownloadBar from '../components/DownloadBar';

const DEFAULT_RENDER = {
  wait_until: 'networkidle', wait_ms: 500, timeout_ms: 30000,
  stealth: true, use_cache: true, screenshot: false, full_page_screenshot: false,
};

export default function ScrapePage({ notify }) {
  const [url, setUrl] = useState('');
  const [render, setRender] = useState(DEFAULT_RENDER);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [tab, setTab] = useState('markdown'); // markdown | html | links | screenshot
  const [picker, setPicker] = useState('sections'); // sections | selectors | click
  const [secSel, setSecSel] = useState({});
  const [selectors, setSelectors] = useState([]);
  const [pickMode, setPickMode] = useState(false);
  const [extraction, setExtraction] = useState(null);

  const run = async () => {
    if (!url.trim()) { notify('URL required', 'error'); return; }
    setLoading(true); setResult(null); setExtraction(null);
    try {
      const data = await api.scrape({
        url: url.trim(), render,
        formats: ['markdown', 'html', 'links'],
        only_main_content: true,
      });
      setResult(data);
      notify(`Scraped · ${data.sections.length} sections · ${data.links.length} links${data.cached ? ' (cached)' : ''}`);
    } catch (e) { notify(e.message || 'Scrape failed', 'error'); }
    finally { setLoading(false); }
  };

  const toggleSec = (id) => setSecSel(s => ({ ...s, [id]: !s[id] }));
  const selAll = () => { if (!result) return; const m = {}; result.sections.forEach(s => m[s.id] = true); setSecSel(m); };

  const extract = async () => {
    const sections = Object.entries(secSel).filter(([,v]) => v).map(([id]) => ({ id }));
    const sels = selectors.filter(s => s.css.trim());
    if (!sections.length && !sels.length) { notify('Pick sections or selectors first', 'error'); return; }
    try {
      const data = await api.extract({
        url: result.url, use_cache: true, render,
        sections, selectors: sels,
      });
      setExtraction(data);
      notify(`Extracted ${data.rows.length} row(s)`);
    } catch (e) { notify(e.message || 'Extract failed', 'error'); }
  };

  const onClickPick = (sel, text) => {
    setSelectors(rows => [...rows, { css: sel, label: text?.slice(0, 20) || `field_${rows.length+1}`, attr: '', multi: false }]);
    setPickMode(false);
    notify(`Added selector: ${sel.slice(0, 60)}`);
  };

  return (
    <div className="space-y-4">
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
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
          {/* Left: picker panel */}
          <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-2xl flex flex-col">
            <div className="flex border-b border-slate-800 text-[11px] font-bold">
              {[
                { k: 'sections', icon: ListTree, label: 'Sections' },
                { k: 'selectors', icon: FileCode2, label: 'CSS' },
                { k: 'click', icon: MousePointerClick, label: 'Click-pick' },
              ].map(t => (
                <button key={t.k} onClick={() => setPicker(t.k)}
                  className={`flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 ${picker === t.k ? 'bg-slate-800 text-white' : 'text-slate-400 hover:text-white'}`}>
                  <t.icon size={12} /> {t.label}
                </button>
              ))}
            </div>
            <div className="flex-1 flex flex-col">
              {picker === 'sections' && (
                <SectionPicker sections={result.sections} selected={secSel}
                  onToggle={toggleSec} onSelectAll={selAll} onClear={() => setSecSel({})} />
              )}
              {picker === 'selectors' && (
                <SelectorPicker rows={selectors} onChange={setSelectors}
                  onPickClick={() => { setTab('html'); setPicker('click'); setPickMode(true); }} />
              )}
              {picker === 'click' && (
                <div className="p-3 text-[11px] text-slate-400 space-y-2">
                  <p>Switch preview to <b>HTML</b> tab → toggle pick mode → click any element.</p>
                  <button onClick={() => { setPickMode(x => !x); setTab('html'); }}
                    className={`px-3 py-1.5 rounded-lg text-[11px] font-bold ${pickMode ? 'bg-amber-500 text-slate-900' : 'bg-slate-800 text-slate-200'}`}>
                    {pickMode ? 'Pick mode: ON' : 'Enable pick mode'}
                  </button>
                  <SelectorPicker rows={selectors} onChange={setSelectors} />
                </div>
              )}
            </div>
            <div className="p-3 border-t border-slate-800 flex items-center justify-between gap-2">
              <button onClick={extract}
                className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-[11px] font-bold">
                Extract →
              </button>
              <span className="text-[10px] text-slate-500">
                {Object.values(secSel).filter(Boolean).length} sec · {selectors.filter(s => s.css).length} sel
              </span>
            </div>
          </div>

          {/* Right: preview tabs */}
          <div className="lg:col-span-3 bg-slate-900 border border-slate-800 rounded-2xl p-3 flex flex-col">
            <div className="flex items-center justify-between gap-2 border-b border-slate-800 pb-2 mb-2">
              <div className="flex gap-1 text-[11px]">
                {['markdown', 'html', 'links', 'screenshot'].map(t => (
                  <button key={t} onClick={() => setTab(t)}
                    className={`px-3 py-1.5 rounded-lg font-bold ${tab === t ? 'bg-indigo-600 text-white' : 'bg-slate-800 text-slate-400 hover:text-white'}`}>
                    {t}
                  </button>
                ))}
              </div>
              <div className="text-[10px] text-slate-500 truncate max-w-xs">{result.title}</div>
            </div>
            {tab === 'markdown' && <MarkdownPane md={result.markdown} />}
            {tab === 'html' && <ClickPickFrame html={result.html} pickMode={pickMode} onPick={onClickPick} />}
            {tab === 'links' && (
              <div className="overflow-auto" style={{ maxHeight: '70vh' }}>
                {result.links.map((l, i) => (
                  <a key={i} href={l} target="_blank" rel="noreferrer"
                    className="flex items-center gap-1.5 px-2 py-1 text-[11px] text-indigo-300 hover:bg-slate-800 rounded truncate">
                    <Link2 size={10} /> {l}
                  </a>
                ))}
              </div>
            )}
            {tab === 'screenshot' && (
              result.screenshot_url
                ? <img src={result.screenshot_url} className="rounded-xl border border-slate-800 max-h-[70vh] object-contain mx-auto" alt="screenshot" />
                : <div className="text-slate-500 text-xs italic p-4"><ImageIcon size={14} className="inline mr-1" /> Enable screenshot in render options & rescrape.</div>
            )}
          </div>
        </div>
      )}

      {/* Extraction results */}
      {extraction && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h3 className="text-xs font-bold text-white">Extracted · {extraction.rows.length} row(s) × {extraction.columns.length} col(s)</h3>
            <DownloadBar rows={extraction.rows} columns={extraction.columns}
              filename="scrape_extract" notify={notify} />
          </div>
          <div className="overflow-auto max-h-96 border border-slate-800 rounded-xl">
            <table className="w-full text-[11px] text-slate-300">
              <thead className="bg-slate-950 sticky top-0">
                <tr>{extraction.columns.map(c => (
                  <th key={c} className="text-left px-2 py-1.5 border-b border-slate-800 text-[10px] uppercase text-slate-400">{c}</th>
                ))}</tr>
              </thead>
              <tbody>
                {extraction.rows.map((r, i) => (
                  <tr key={i} className="hover:bg-slate-800/40 border-b border-slate-800/50">
                    {extraction.columns.map(c => (
                      <td key={c} className="px-2 py-1.5 align-top max-w-sm">
                        <div className="truncate max-h-16 overflow-hidden whitespace-pre-wrap">{String(r[c] ?? '')}</div>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
