import React from 'react';
import { ListTree, CheckSquare, Square } from 'lucide-react';

/**
 * Checkbox tree of headings (H1..H6). Scrollable, compact.
 */
export default function SectionPicker({ sections, selected, onToggle, onSelectAll, onClear }) {
  if (!sections || !sections.length)
    return <p className="text-xs text-slate-500 italic px-2">No sections detected. Try the Selector tab.</p>;
  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between px-2 py-1.5 border-b border-slate-800">
        <div className="flex items-center gap-1.5 text-[11px] font-bold text-slate-300">
          <ListTree size={13} className="text-indigo-400" /> {sections.length} sections
        </div>
        <div className="flex gap-1">
          <button onClick={onSelectAll} className="text-[10px] px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300">All</button>
          <button onClick={onClear} className="text-[10px] px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300">None</button>
        </div>
      </div>
      <div className="flex-1 overflow-auto p-1.5 space-y-0.5" style={{ maxHeight: '55vh' }}>
        {sections.map(s => {
          const on = !!selected[s.id];
          return (
            <button key={s.id} onClick={() => onToggle(s.id)}
              className={`w-full text-left flex items-start gap-2 px-2 py-1.5 rounded hover:bg-slate-800 transition ${on ? 'bg-indigo-600/15' : ''}`}
              style={{ paddingLeft: 8 + (s.level - 1) * 10 }}>
              {on ? <CheckSquare size={13} className="text-indigo-400 mt-0.5 shrink-0" />
                  : <Square size={13} className="text-slate-500 mt-0.5 shrink-0" />}
              <div className="min-w-0">
                <div className="text-[11px] font-semibold text-slate-200 truncate">{s.heading}</div>
                <div className="text-[9px] text-slate-500 truncate">H{s.level} · {s.md?.length || 0} chars</div>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
