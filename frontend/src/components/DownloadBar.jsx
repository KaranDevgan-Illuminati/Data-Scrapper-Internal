import React from 'react';
import { Download } from 'lucide-react';
import { api } from '../api';

export default function DownloadBar({ rows, columns, filename = 'illuminati_export', disabled, notify }) {
  const run = async (format) => {
    if (!rows || !rows.length) { notify?.('Nothing to export', 'error'); return; }
    try {
      await api.download({ rows, columns, format, filename });
      notify?.(`Downloaded ${format.toUpperCase()}`);
    } catch (e) { notify?.(e.message || 'Export failed', 'error'); }
  };
  const btn = (f, label, cls) => (
    <button disabled={disabled} onClick={() => run(f)}
      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[11px] font-bold transition disabled:opacity-40 ${cls}`}>
      <Download size={12} /> {label}
    </button>
  );
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-[10px] text-slate-500 uppercase tracking-wider font-bold">Download:</span>
      {btn('csv', 'CSV', 'bg-emerald-600 hover:bg-emerald-500 text-white')}
      {btn('json', 'JSON', 'bg-amber-600 hover:bg-amber-500 text-white')}
      {btn('xlsx', 'XLSX', 'bg-sky-600 hover:bg-sky-500 text-white')}
      {btn('md', 'MD', 'bg-violet-600 hover:bg-violet-500 text-white')}
    </div>
  );
}
