import React, { useEffect, useState } from 'react';
import { RefreshCw, ExternalLink } from 'lucide-react';
import { api } from '../api';

export default function JobsPage({ notify, onOpenBatch }) {
  const [jobs, setJobs] = useState([]);
  const [batches, setBatches] = useState([]);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const [jList, bList] = await Promise.all([api.listJobs(), api.listBatches()]);
      setJobs(jList);
      setBatches(bList);
    } catch (e) {
      notify(e.message || 'Failed to load jobs', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-slate-900">Background Jobs & Batches</h2>
        <button onClick={load} className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg text-[11px] font-bold">
          <RefreshCw size={12} className={loading ? 'animate-spin' : ''} /> Refresh
        </button>
      </div>

      {batches.length > 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden">
          <div className="px-3 py-2 border-b border-slate-800 text-xs font-bold text-white">Multi-URL Batches</div>
          <table className="w-full text-[11px] text-slate-300">
            <thead className="bg-slate-950">
              <tr>
                <th className="text-left px-3 py-2">Batch</th>
                <th className="text-left px-3 py-2">Status</th>
                <th className="text-left px-3 py-2">Progress</th>
                <th className="text-left px-3 py-2">Concurrency</th>
                <th className="text-left px-3 py-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {batches.map(b => (
                <tr key={b.id} className="border-t border-slate-800">
                  <td className="px-3 py-2 font-semibold text-white">{b.name || b.id.slice(0, 8)}</td>
                  <td className="px-3 py-2 font-bold">{b.status}</td>
                  <td className="px-3 py-2">{b.completed}/{b.total} done ({b.failed} failed)</td>
                  <td className="px-3 py-2">{b.concurrency}×</td>
                  <td className="px-3 py-2">
                    <button onClick={() => onOpenBatch?.(b.id)}
                      className="inline-flex items-center gap-1 text-indigo-300 hover:text-indigo-200 font-bold">
                      Open cards <ExternalLink size={11} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden">
        <div className="px-3 py-2 border-b border-slate-800 text-xs font-bold text-white">Individual Jobs</div>
        <table className="w-full text-[11px] text-slate-300">
          <thead className="bg-slate-950">
            <tr>
              <th className="text-left px-3 py-2">ID</th>
              <th className="text-left px-3 py-2">Kind</th>
              <th className="text-left px-3 py-2">Status</th>
              <th className="text-left px-3 py-2">Progress</th>
              <th className="text-left px-3 py-2">Message</th>
            </tr>
          </thead>
          <tbody>
            {jobs.length === 0 && (
              <tr><td colSpan={5} className="text-center text-slate-500 italic py-6">No jobs yet.</td></tr>
            )}
            {jobs.map(j => (
              <tr key={j.id} className="border-t border-slate-800">
                <td className="px-3 py-2 font-mono text-indigo-300">{j.id.slice(0, 8)}</td>
                <td className="px-3 py-2">{j.kind}{j.batch_id ? ' (batch)' : ''}</td>
                <td className="px-3 py-2 font-bold">{j.status}</td>
                <td className="px-3 py-2">{Math.round((j.progress || 0) * 100)}%</td>
                <td className="px-3 py-2 text-slate-400 truncate max-w-md">{j.message}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
