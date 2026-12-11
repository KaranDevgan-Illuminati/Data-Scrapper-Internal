import React, { useMemo, useState } from 'react';
import { Sparkles, RefreshCw, Search } from 'lucide-react';

const KIND_COLORS = {
  jsonld:            'bg-emerald-600/20 text-emerald-300 border-emerald-700',
  microdata:         'bg-teal-600/20    text-teal-300    border-teal-700',
  meta:              'bg-sky-600/20     text-sky-300     border-sky-700',
  heading:           'bg-indigo-600/20  text-indigo-300  border-indigo-700',
  repeat_container:  'bg-amber-600/20   text-amber-300   border-amber-700',
  repeat_field:      'bg-amber-500/10   text-amber-200   border-amber-800',
  heuristic:         'bg-slate-600/30   text-slate-300   border-slate-700',
};

export default function AutoFieldPicker({
  candidates, selected, onToggle, onSelectAll, onClear, onDetect, detecting,
}) {
  const [q, setQ] = useState('');
  const [kindFilter, setKindFilter] = useState('all');

  const kinds = useMemo(() => {
    const set = new Set(candidates.map(c => c.kind));
    return ['all', ...Array.from(set)];
  }, [candidates]);

  const filtered = useMemo(() => {
    const ql = q.trim().toLowerCase();
    return candidates.filter(c =>
      (kindFilter === 'all' || c.kind === kindFilter) &&
      (!ql || (c.key + ' ' + c.label + ' ' + (c.samples || []).join(' ')).toLowerCase().includes(ql))
    );
  }, [candidates, q, kindFilter]);

  return (
    <div className="flex flex-col flex-1 min-h-0">
      <div className="p-3 border-b border-slate-800 space-y-2">
        <div className="flex gap-2">
          <button
            onClick={onDetect}
            disabled={detecting}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-fuchsia-600 hover:bg-fuchsia-500 disabled:opacity-50 text-white rounded-lg text-[11px] font-bold">
            {detecting ? <RefreshCw size={12} className="animate-spin" /> : <Sparkles size={12} />}
            {detecting ? 'Analysing…' : (candidates.length ? 'Re-detect' : 'Auto-detect fields')}
          </button>
          {candidates.length > 0 && (
            <>
              <button onClick={onSelectAll} className="px-2 py-1.5 bg-slate-800 hover:bg-slate-700 text-[10px] rounded-lg text-slate-200">All</button>
              <button onClick={onClear}     className="px-2 py-1.5 bg-slate-800 hover:bg-slate-700 text-[10px] rounded-lg text-slate-200">None</button>
            </>
          )}
        </div>
        {candidates.length > 0 && (
          <>
            <div className="relative">
              <Search size={11} className="absolute left-2 top-1/2 -translate-y-1/2 text-slate-500" />
              <input
                value={q} onChange={e => setQ(e.target.value)}
                placeholder="filter fields / samples…"
                className="w-full bg-slate-950 border border-slate-800 rounded-lg pl-7 pr-2 py-1.5 text-[11px] text-slate-200" />
            </div>
            <div className="flex flex-wrap gap-1">
              {kinds.map(k => (
                <button key={k} onClick={() => setKindFilter(k)}
                  className={`px-2 py-0.5 rounded text-[10px] border ${kindFilter === k ? 'bg-indigo-600 text-white border-indigo-500' : 'bg-slate-900 text-slate-400 border-slate-700 hover:text-white'}`}>
                  {k}{k !== 'all' && ` · ${candidates.filter(c => c.kind === k).length}`}
                </button>
              ))}
            </div>
          </>
        )}
      </div>

      <div className="flex-1 overflow-auto">
        {candidates.length === 0 && !detecting && (
          <div className="p-6 text-center text-[11px] text-slate-500">
            Click <b className="text-fuchsia-400">Auto-detect fields</b> to scan the rendered page
            for structured data (JSON-LD / meta / microdata) and repeated card groups.
            You pick the columns, we build a CSV.
          </div>
        )}
        {filtered.map((c, i) => {
          const id = c.key + '|' + (c.selector || '') + '|' + (c.attr || '');
          const on = !!selected[id];
          return (
            <label key={id + i}
              className={`flex items-start gap-2 px-3 py-2 border-b border-slate-800/60 cursor-pointer text-[11px] ${on ? 'bg-emerald-900/20' : 'hover:bg-slate-800/40'}`}>
              <input type="checkbox" checked={on}
                onChange={() => onToggle(id, c)}
                className="mt-0.5 accent-emerald-500" />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className={`px-1.5 py-0.5 rounded border text-[9px] uppercase tracking-wide ${KIND_COLORS[c.kind] || KIND_COLORS.heuristic}`}>
                    {c.kind}
                  </span>
                  <span className="font-mono text-slate-200 truncate" title={c.key}>{c.label || c.key}</span>
                  {c.multi && <span className="text-[9px] text-amber-300">×{c.count}</span>}
                </div>
                {c.selector && (
                  <div className="text-[10px] text-slate-500 font-mono truncate" title={c.selector}>
                    {c.selector}{c.attr ? ` @${c.attr}` : ''}
                  </div>
                )}
                {c.jsonld_path && (
                  <div className="text-[10px] text-emerald-400/70 font-mono truncate">
                    jsonld {c.jsonld_path.type ? `(${c.jsonld_path.type})` : ''} / {(c.jsonld_path.path || []).join('.')}
                  </div>
                )}
                {c.samples && c.samples.length > 0 && (
                  <div className="text-[10px] text-slate-400 mt-0.5 line-clamp-2">
                    e.g. {c.samples.slice(0, 3).map(s => `"${s}"`).join(', ')}
                  </div>
                )}
              </div>
            </label>
          );
        })}
      </div>
    </div>
  );
}
