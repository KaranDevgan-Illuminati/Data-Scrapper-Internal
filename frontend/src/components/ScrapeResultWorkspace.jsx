import React, { useEffect, useState } from 'react';
import {
  Image as ImageIcon, FileCode2, Link2, ListTree,
  MousePointerClick, Sparkles, Braces,
} from 'lucide-react';
import { api } from '../api';
import MarkdownPane from './MarkdownPane';
import SectionPicker from './SectionPicker';
import SelectorPicker from './SelectorPicker';
import ClickPickFrame from './ClickPickFrame';
import DownloadBar from './DownloadBar';
import AutoFieldPicker from './AutoFieldPicker';

/**
 * Reusable single-URL scraped result viewer + field picker + table extractor.
 * Used by both ScrapePage (single URL) and BatchScrapePage (per-URL detail page).
 */
export default function ScrapeResultWorkspace({
  result,
  render,
  notify,
  filenamePrefix = 'scrape_extract',
  params = null,
  savedState = null,
  onSaveState = null,
}) {
  const [tab, setTab] = useState(savedState?.tab || 'markdown');
  const [picker, setPicker] = useState(savedState?.picker || 'auto');
  const [secSel, setSecSel] = useState(savedState?.secSel || {});
  const [selectors, setSelectors] = useState(savedState?.selectors || []);
  const [pickMode, setPickMode] = useState(false);
  const [extraction, setExtraction] = useState(savedState?.extraction || null);
  const [candidates, setCandidates] = useState(savedState?.candidates || []);
  const [autoSel, setAutoSel] = useState(savedState?.autoSel || {});
  const [detecting, setDetecting] = useState(false);

  // Persist workspace state back to parent when switching between URL cards
  useEffect(() => {
    onSaveState?.({
      tab, picker, secSel, selectors, extraction, candidates, autoSel,
    });
  }, [tab, picker, secSel, selectors, extraction, candidates, autoSel]);

  if (!result) return null;

  const detect = async () => {
    setDetecting(true);
    try {
      const data = await api.detect({ url: result.url, use_cache: true, render });
      setCandidates(data.candidates || []);
      notify?.(`Detected ${data.candidates.length} field candidate(s)`);
    } catch (e) {
      notify?.(e.message || 'Detect failed', 'error');
    } finally {
      setDetecting(false);
    }
  };

  const toggleAuto = (id, cand) => setAutoSel(s => {
    const next = { ...s };
    if (next[id]) delete next[id]; else next[id] = cand;
    return next;
  });

  const autoSelAll = () => {
    const m = {};
    candidates.forEach(c => {
      m[c.key + '|' + (c.selector || '') + '|' + (c.attr || '')] = c;
    });
    setAutoSel(m);
  };
  const autoSelClear = () => setAutoSel({});

  const toggleSec = (id) => setSecSel(s => ({ ...s, [id]: !s[id] }));
  const selAll = () => {
    const m = {};
    (result.sections || []).forEach(s => { m[s.id] = true; });
    setSecSel(m);
  };

  const extract = async () => {
    const sections = Object.entries(secSel).filter(([, v]) => v).map(([id]) => ({ id }));
    const manual = selectors.filter(s => s.css.trim());
    const auto = Object.values(autoSel).map(c => ({
      css: c.selector || '',
      label: c.label || c.key,
      attr: c.attr || null,
      multi: !!c.multi,
      jsonld_path: c.jsonld_path || null,
      container_selector: c.container_selector || null,
      field_selector: c.field_selector || null,
      group_id: c.group_id || null,
    }));
    const sels = [...manual, ...auto];
    if (!sections.length && !sels.length) {
      notify?.('Pick sections, selectors or auto-fields first', 'error');
      return;
    }
    try {
      const data = await api.extract({
        url: result.url, use_cache: true, render,
        sections, selectors: sels,
      });
      setExtraction(data);
      notify?.(`Extracted ${data.rows.length} row(s)`);
    } catch (e) {
      notify?.(e.message || 'Extract failed', 'error');
    }
  };

  const onClickPick = (sel, text) => {
    setSelectors(rows => [
      ...rows,
      { css: sel, label: text?.slice(0, 20) || `field_${rows.length + 1}`, attr: '', multi: false },
    ]);
    setPickMode(false);
    notify?.(`Added selector: ${sel.slice(0, 60)}`);
  };

  const previewTabs = ['markdown', 'html', 'links', 'screenshot'];
  if (params || result.meta) previewTabs.push('json');

  const sections = result.sections || [];
  const links = result.links || [];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        {/* Left: picker panel */}
        <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-2xl flex flex-col">
          <div className="flex border-b border-slate-800 text-[11px] font-bold">
            {[
              { k: 'auto',      icon: Sparkles,          label: 'Auto-detect' },
              { k: 'sections',  icon: ListTree,          label: 'Page sections' },
              { k: 'selectors', icon: FileCode2,         label: 'Advanced (CSS)' },
              { k: 'click',     icon: MousePointerClick, label: 'Click to pick' },
            ].map(t => (
              <button key={t.k} onClick={() => setPicker(t.k)}
                className={`flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 ${picker === t.k ? 'bg-slate-800 text-white' : 'text-slate-400 hover:text-white'}`}>
                <t.icon size={12} /> {t.label}
              </button>
            ))}
          </div>
          <div className="flex-1 flex flex-col">
            {picker === 'auto' && (
              <AutoFieldPicker
                candidates={candidates}
                selected={autoSel}
                onToggle={toggleAuto}
                onSelectAll={autoSelAll}
                onClear={autoSelClear}
                onDetect={detect}
                detecting={detecting}
              />
            )}
            {picker === 'sections' && (
              <SectionPicker sections={sections} selected={secSel}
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
              className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-[11px] font-bold">
              Build my table →
            </button>
            <span className="text-[10px] text-slate-500">
              {Object.values(secSel).filter(Boolean).length} section · {selectors.filter(s => s.css).length} css · {Object.keys(autoSel).length} auto-field
            </span>
          </div>
        </div>

        {/* Right: preview tabs */}
        <div className="lg:col-span-3 bg-slate-900 border border-slate-800 rounded-2xl p-3 flex flex-col">
          <div className="flex items-center justify-between gap-2 border-b border-slate-800 pb-2 mb-2 flex-wrap">
            <div className="flex gap-1 text-[11px] flex-wrap">
              {previewTabs.map(t => (
                <button key={t} onClick={() => setTab(t)}
                  className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg font-bold ${tab === t ? 'bg-indigo-600 text-white' : 'bg-slate-800 text-slate-400 hover:text-white'}`}>
                  {t === 'json' && <Braces size={11} />}
                  {t === 'json' ? 'params & meta' : t}
                </button>
              ))}
            </div>
            <div className="text-[10px] text-slate-500 truncate max-w-xs">{result.title}</div>
          </div>

          {tab === 'markdown' && <MarkdownPane md={result.markdown} />}
          {tab === 'html' && (
            result.html
              ? <ClickPickFrame html={result.html} pickMode={pickMode} onPick={onClickPick} />
              : <div className="text-slate-500 text-xs italic p-4">HTML format was not requested for this job.</div>
          )}
          {tab === 'links' && (
            <div className="overflow-auto" style={{ maxHeight: '70vh' }}>
              {links.length === 0
                ? <div className="text-slate-500 text-xs italic p-4">No links extracted.</div>
                : links.map((l, i) => (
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
          {tab === 'json' && (
            <pre className="overflow-auto bg-slate-950/70 border border-slate-800 rounded-xl p-3 text-[11px] text-slate-300 font-mono"
              style={{ maxHeight: '70vh' }}>
              {JSON.stringify({
                parameters: params,
                response_meta: {
                  url: result.url,
                  title: result.title,
                  cached: result.cached,
                  sections_count: sections.length,
                  links_count: links.length,
                  screenshot_url: result.screenshot_url,
                  meta: result.meta,
                },
              }, null, 2)}
            </pre>
          )}
        </div>
      </div>

      {/* Extraction results */}
      {extraction && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h3 className="text-xs font-bold text-white">Extracted · {extraction.rows.length} row(s) × {extraction.columns.length} col(s)</h3>
            <DownloadBar rows={extraction.rows} columns={extraction.columns}
              filename={filenamePrefix} notify={notify} />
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
