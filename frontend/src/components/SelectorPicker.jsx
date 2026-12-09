import React from 'react';
import { Plus, Trash2, MousePointerClick } from 'lucide-react';

/**
 * CSS-selector list editor. Rows: {css, label, attr, multi}.
 * Also supports click-to-pick via ClickPickFrame (parent supplies rendered HTML in iframe).
 */
export default function SelectorPicker({ rows, onChange, onPickClick }) {
  const add = () => onChange([...rows, { css: '', label: '', attr: '', multi: false }]);
  const update = (i, patch) => onChange(rows.map((r, idx) => idx === i ? { ...r, ...patch } : r));
  const remove = (i) => onChange(rows.filter((_, idx) => idx !== i));
  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between px-2 py-1.5 border-b border-slate-800">
        <div className="text-[11px] font-bold text-slate-300">CSS Selectors</div>
        <div className="flex gap-1">
          {onPickClick && (
            <button onClick={onPickClick} title="Click element in preview"
              className="text-[10px] px-2 py-0.5 rounded bg-indigo-600/30 border border-indigo-500/40 text-indigo-200 inline-flex items-center gap-1">
              <MousePointerClick size={10} /> Pick
            </button>
          )}
          <button onClick={add} className="text-[10px] px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 inline-flex items-center gap-1">
            <Plus size={10} /> Add
          </button>
        </div>
      </div>
      <div className="flex-1 overflow-auto p-2 space-y-2" style={{ maxHeight: '55vh' }}>
        {rows.length === 0 && (
          <p className="text-[11px] text-slate-500 italic">No selectors. Add one or click an element in preview.</p>
        )}
        {rows.map((r, i) => (
          <div key={i} className="bg-slate-900 border border-slate-800 rounded-lg p-2 space-y-1.5">
            <div className="flex gap-1.5">
              <input value={r.label} onChange={e => update(i, { label: e.target.value })}
                placeholder="column name"
                className="flex-1 bg-slate-950 border border-slate-800 rounded px-2 py-1 text-[11px] text-slate-200" />
              <button onClick={() => remove(i)} className="text-red-400 hover:text-red-300 p-1">
                <Trash2 size={12} />
              </button>
            </div>
            <input value={r.css} onChange={e => update(i, { css: e.target.value })}
              placeholder="CSS selector e.g. .review-text"
              className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-[11px] font-mono text-emerald-300" />
            <div className="flex items-center gap-3 text-[10px] text-slate-400">
              <input value={r.attr || ''} onChange={e => update(i, { attr: e.target.value })}
                placeholder="attr (optional, e.g. href)"
                className="flex-1 bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200" />
              <label className="inline-flex items-center gap-1 cursor-pointer">
                <input type="checkbox" checked={!!r.multi}
                  onChange={e => update(i, { multi: e.target.checked })}
                  className="accent-indigo-500" /> multi
              </label>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
