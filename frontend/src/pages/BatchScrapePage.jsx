import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Layers, Upload, FileSpreadsheet, FileText, Plus, Trash2, Play,
  RefreshCw, CheckCircle2, AlertCircle, Clock, XCircle, ArrowLeft,
  ChevronLeft, ChevronRight, SlidersHorizontal, ExternalLink, Search,
  RotateCcw, Ban, Sparkles,
} from 'lucide-react';
import { api } from '../api';
import RenderOptions from '../components/RenderOptions';
import DownloadBar from '../components/DownloadBar';
import ScrapeResultWorkspace from '../components/ScrapeResultWorkspace';

const DEFAULT_RENDER = {
  wait_until: 'networkidle',
  wait_ms: 500,
  timeout_ms: 30000,
  stealth: true,
  auto_engine_fallback: true,
  use_cache: true,
  screenshot: false,
  full_page_screenshot: false,
  retries: 2,
};

const ACTIVE_BATCH_KEY = 'illuminati_active_batch_id';

function extractUrlsFromText(text) {
  const lines = String(text || '').split(/\r?\n/);
  const out = [];
  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) continue;
    // Support optional "url | label" or "label, url"
    if (trimmed.includes('|')) {
      const [a, b] = trimmed.split('|').map(s => s.trim());
      const normA = normalizeClientUrl(a);
      const normB = normalizeClientUrl(b);
      if (normA) { out.push({ url: normA, label: b || null }); continue; }
      if (normB) { out.push({ url: normB, label: a || null }); continue; }
    }
    const tokens = trimmed.split(/[\s,;]+/).filter(Boolean);
    for (const tok of tokens) {
      const norm = normalizeClientUrl(tok);
      if (norm) out.push({ url: norm, label: null });
    }
  }
  return out;
}

function normalizeClientUrl(raw) {
  if (!raw) return null;
  let s = String(raw).trim().replace(/^["']|["']$/g, '');
  if (!s) return null;
  if (s.startsWith('www.')) s = 'https://' + s;
  try {
    const u = new URL(s);
    if (u.protocol === 'http:' || u.protocol === 'https:') return u.href;
  } catch {
    return null;
  }
  return null;
}

function formatDuration(ms) {
  if (ms == null) return '—';
  if (ms < 1000) return `${ms}ms`;
  const s = ms / 1000;
  if (s < 60) return `${s.toFixed(1)}s`;
  const m = Math.floor(s / 60);
  const rem = Math.round(s % 60);
  return `${m}m ${rem}s`;
}

function StatusBadge({ status }) {
  const cfg = {
    pending:   { bg: 'bg-slate-800 text-slate-300 border-slate-700',       icon: Clock,        label: 'Pending' },
    running:   { bg: 'bg-amber-500/15 text-amber-300 border-amber-600/40', icon: RefreshCw,    label: 'Running', spin: true },
    done:      { bg: 'bg-emerald-500/15 text-emerald-300 border-emerald-600/40', icon: CheckCircle2, label: 'Done' },
    partial:   { bg: 'bg-amber-500/15 text-amber-300 border-amber-600/40', icon: AlertCircle,  label: 'Partial' },
    error:     { bg: 'bg-red-500/15 text-red-300 border-red-600/40',       icon: AlertCircle,  label: 'Failed' },
    cancelled: { bg: 'bg-slate-700/40 text-slate-400 border-slate-700',    icon: XCircle,      label: 'Cancelled' },
  }[status] || { bg: 'bg-slate-800 text-slate-300 border-slate-700', icon: Clock, label: status };
  const Icon = cfg.icon;
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10px] font-bold ${cfg.bg}`}>
      <Icon size={10} className={cfg.spin ? 'animate-spin' : ''} />
      {cfg.label}
    </span>
  );
}

export default function BatchScrapePage({ notify, initialBatchId = null }) {
  // View mode: 'composer' | 'batch'
  const [mode, setMode] = useState('composer');
  const [batches, setBatches] = useState([]);
  const [activeBatchId, setActiveBatchId] = useState(
    () => initialBatchId || localStorage.getItem(ACTIVE_BATCH_KEY) || null
  );
  const [batchData, setBatchData] = useState(null);
  const [selectedJobId, setSelectedJobId] = useState(null);
  const [jobDetails, setJobDetails] = useState({}); // jobId -> full JobStatus
  const [workspaceStates, setWorkspaceStates] = useState({}); // jobId -> saved ScrapeResultWorkspace state
  const [loadingJob, setLoadingJob] = useState(false);

  // Composer state
  const [inputTab, setInputTab] = useState('manual'); // manual | csv | excel
  const [manualText, setManualText] = useState('');
  const [singleUrl, setSingleUrl] = useState('');
  const [singleLabel, setSingleLabel] = useState('');
  const [queue, setQueue] = useState([]); // [{ id, url, label, customRender }]
  const [editingQueueIdx, setEditingQueueIdx] = useState(null);
  const [batchName, setBatchName] = useState('');
  const [concurrency, setConcurrency] = useState(3);
  const [formats, setFormats] = useState(['markdown', 'html', 'links']);
  const [onlyMain, setOnlyMain] = useState(true);
  const [render, setRender] = useState(DEFAULT_RENDER);
  const [launching, setLaunching] = useState(false);

  // File upload state (CSV / Excel)
  const [uploadedFile, setUploadedFile] = useState(null);
  const [parseMeta, setParseMeta] = useState(null);
  const [parsingFile, setParsingFile] = useState(false);
  const [replaceOnImport, setReplaceOnImport] = useState(false);

  // Cards filtering
  const [statusFilter, setStatusFilter] = useState('all');
  const [searchQ, setSearchQ] = useState('');

  // Per-URL retry parameter editor
  const [editParamsOpen, setEditParamsOpen] = useState(false);
  const [retryRender, setRetryRender] = useState(null);
  const [retryingJob, setRetryingJob] = useState(false);

  const fileInputRef = useRef(null);

  const loadBatches = useCallback(async () => {
    try {
      const list = await api.listBatches();
      setBatches(list);
      return list;
    } catch {
      return [];
    }
  }, []);

  const loadBatchDetail = useCallback(async (id) => {
    if (!id) return null;
    try {
      const d = await api.getBatch(id);
      setBatchData(d);
      return d;
    } catch (e) {
      if (e.status === 404) {
        localStorage.removeItem(ACTIVE_BATCH_KEY);
        setActiveBatchId(null);
      }
      return null;
    }
  }, []);

  // Initial load
  useEffect(() => {
    (async () => {
      const list = await loadBatches();
      const targetId = initialBatchId || localStorage.getItem(ACTIVE_BATCH_KEY);
      if (targetId) {
        const d = await loadBatchDetail(targetId);
        if (d) setMode('batch');
      } else if (list.length > 0 && queue.length === 0) {
        // Stay on composer by default, but batches are clickable in history bar
      }
    })();
  }, [initialBatchId]);

  useEffect(() => {
    if (initialBatchId) {
      setActiveBatchId(initialBatchId);
      setSelectedJobId(null);
      setMode('batch');
      loadBatchDetail(initialBatchId);
    }
  }, [initialBatchId]);

  // Poll active batch while running/pending
  useEffect(() => {
    if (!activeBatchId || mode !== 'batch') return;
    localStorage.setItem(ACTIVE_BATCH_KEY, activeBatchId);
    let stop = false;
    let timer = null;

    const tick = async () => {
      const d = await loadBatchDetail(activeBatchId);
      if (stop || !d) return;
      const active = d.status === 'pending' || d.status === 'running' || d.running > 0 || d.pending > 0;
      if (active) {
        timer = setTimeout(tick, 1200);
      } else {
        loadBatches();
      }
    };
    tick();
    return () => {
      stop = true;
      if (timer) clearTimeout(timer);
    };
  }, [activeBatchId, mode, loadBatchDetail, loadBatches]);

  // Fetch full job payload when user opens a URL card (or when that job transitions to done)
  const selectedSummary = useMemo(
    () => batchData?.jobs?.find(j => j.id === selectedJobId) || null,
    [batchData, selectedJobId]
  );

  const fetchJobDetail = useCallback(async (jobId) => {
    if (!jobId) return;
    setLoadingJob(true);
    try {
      const full = await api.getJob(jobId);
      setJobDetails(prev => ({ ...prev, [jobId]: full }));
    } catch (e) {
      notify?.(e.message || 'Failed to load URL details', 'error');
    } finally {
      setLoadingJob(false);
    }
  }, [notify]);

  useEffect(() => {
    if (!selectedJobId) return;
    const cached = jobDetails[selectedJobId];
    const summaryStatus = selectedSummary?.status;
    if (!cached || (summaryStatus && cached.status !== summaryStatus) || (summaryStatus === 'done' && !cached.result?.url)) {
      fetchJobDetail(selectedJobId);
    }
    setEditParamsOpen(false);
    if (selectedSummary?.params?.render) {
      setRetryRender(selectedSummary.params.render);
    }
  }, [selectedJobId, selectedSummary?.status]);

  // Queue helpers
  const appendToQueue = (items, replace = false) => {
    setQueue(prev => {
      const base = replace ? [] : [...prev];
      const seen = new Set(base.map(x => x.url));
      let added = 0;
      for (const it of items) {
        if (!it.url || seen.has(it.url)) continue;
        seen.add(it.url);
        base.push({
          id: Math.random().toString(36).slice(2, 10),
          url: it.url,
          label: it.label || '',
          customRender: null,
        });
        added++;
      }
      if (added > 0) notify?.(`Added ${added} URL(s) to queue`);
      else if (items.length > 0) notify?.('All parsed URLs were already in the queue');
      return base;
    });
  };

  const addManualBulk = () => {
    const parsed = extractUrlsFromText(manualText);
    if (!parsed.length) {
      notify?.('No valid http(s) URLs found in input', 'error');
      return;
    }
    appendToQueue(parsed, false);
    setManualText('');
  };

  const addSingleRow = () => {
    const norm = normalizeClientUrl(singleUrl);
    if (!norm) {
      notify?.('Please enter a valid http(s) URL', 'error');
      return;
    }
    appendToQueue([{ url: norm, label: singleLabel.trim() || null }], false);
    setSingleUrl('');
    setSingleLabel('');
  };

  const handleFileUpload = async (file, opts = {}) => {
    if (!file) return;
    setUploadedFile(file);
    setParsingFile(true);
    try {
      const res = await api.parseUrlsFile(file, opts);
      setParseMeta(res);
      if (!batchName.trim() && res.filename) {
        setBatchName(res.filename.replace(/\.[^.]+$/, ''));
      }
      if (res.items.length === 0) {
        notify?.(`No valid http(s) URLs found in ${res.filename}`, 'error');
      } else {
        appendToQueue(res.items, replaceOnImport || Object.keys(opts).length > 0);
      }
    } catch (e) {
      notify?.(e.message || 'Failed to parse uploaded file', 'error');
    } finally {
      setParsingFile(false);
    }
  };

  const toggleFormat = (fmt) => {
    setFormats(prev => {
      if (prev.includes(fmt)) {
        const next = prev.filter(x => x !== fmt);
        return next.length ? next : prev; // keep at least 1
      }
      return [...prev, fmt];
    });
  };

  const launchBatch = async () => {
    if (!queue.length) {
      notify?.('Add at least one URL (manual, CSV, or Excel) before starting', 'error');
      return;
    }
    setLaunching(true);
    try {
      const payload = {
        name: batchName.trim() || `Batch (${queue.length} URLs)`,
        concurrency: Number(concurrency) || 3,
        render,
        formats,
        only_main_content: onlyMain,
        items: queue.map(q => ({
          url: q.url,
          label: q.label?.trim() || null,
          render: q.customRender || null,
        })),
      };
      const res = await api.createBatch(payload);
      setActiveBatchId(res.batch_id);
      localStorage.setItem(ACTIVE_BATCH_KEY, res.batch_id);
      setSelectedJobId(null);
      setJobDetails({});
      setWorkspaceStates({});
      setMode('batch');
      await loadBatchDetail(res.batch_id);
      await loadBatches();
      notify?.(`Launched ${res.total} concurrent scrape job(s)`);
    } catch (e) {
      notify?.(e.message || 'Failed to start batch', 'error');
    } finally {
      setLaunching(false);
    }
  };

  const handleCancelBatch = async () => {
    if (!activeBatchId) return;
    try {
      const d = await api.cancelBatch(activeBatchId);
      setBatchData(d);
      notify?.('Cancelled remaining pending jobs');
    } catch (e) {
      notify?.(e.message || 'Cancel failed', 'error');
    }
  };

  const handleRetryFailed = async () => {
    if (!activeBatchId) return;
    try {
      const d = await api.retryBatchFailed(activeBatchId);
      setBatchData(d);
      notify?.('Retrying failed/cancelled URLs');
    } catch (e) {
      notify?.(e.message || 'Retry failed', 'error');
    }
  };

  const handleRetrySingle = async (jobId, customRenderObj = null) => {
    setRetryingJob(true);
    try {
      const updated = await api.retryJob(jobId, customRenderObj ? { render: customRenderObj } : {});
      setJobDetails(prev => ({ ...prev, [jobId]: updated }));
      setEditParamsOpen(false);
      await loadBatchDetail(activeBatchId);
      notify?.('Re-queued URL job');
    } catch (e) {
      notify?.(e.message || 'Retry failed', 'error');
    } finally {
      setRetryingJob(false);
    }
  };

  const filteredJobs = useMemo(() => {
    const jobs = batchData?.jobs || [];
    const q = searchQ.trim().toLowerCase();
    return jobs.filter(j => {
      if (statusFilter !== 'all' && j.status !== statusFilter) return false;
      if (!q) return true;
      return (
        (j.url || '').toLowerCase().includes(q) ||
        (j.label || '').toLowerCase().includes(q) ||
        (j.title || '').toLowerCase().includes(q)
      );
    });
  }, [batchData, statusFilter, searchQ]);

  const batchExportRows = useMemo(() => {
    return (batchData?.jobs || []).map(j => ({
      url: j.url,
      label: j.label || '',
      status: j.status,
      title: j.title || '',
      sections_count: j.sections_count ?? 0,
      links_count: j.links_count ?? 0,
      markdown_chars: j.markdown_len ?? 0,
      duration_ms: j.duration_ms ?? '',
      cached: j.cached ? 'yes' : 'no',
      engine: j.params?.render?.engine || 'chromium',
      error: j.error || '',
    }));
  }, [batchData]);

  const openBatch = (id) => {
    setActiveBatchId(id);
    setSelectedJobId(null);
    setMode('batch');
    loadBatchDetail(id);
  };

  const selectedIndex = useMemo(
    () => (batchData?.jobs || []).findIndex(j => j.id === selectedJobId),
    [batchData, selectedJobId]
  );

  const activeJobFull = selectedJobId ? jobDetails[selectedJobId] : null;

  return (
    <div className="space-y-4">
      {/* Top Batch History / Mode Bar */}
      <div className="rounded-2xl p-3 flex flex-wrap items-center justify-between gap-2"
           style={{ background: '#ffffff', border: '1px solid #d7ecda' }}>
        <div className="flex items-center gap-2 flex-wrap">
          <button
            onClick={() => { setMode('composer'); setSelectedJobId(null); }}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition ${
              mode === 'composer'
                ? 'bg-emerald-600 text-white shadow-sm'
                : 'bg-emerald-50 text-emerald-800 hover:bg-emerald-100 border border-emerald-200'
            }`}>
            <Plus size={13} /> New Multi-URL Batch
          </button>

          {batches.length > 0 && (
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 ml-1">Batches:</span>
              {batches.slice(0, 6).map(b => {
                const active = mode === 'batch' && activeBatchId === b.id;
                return (
                  <button key={b.id} onClick={() => openBatch(b.id)}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition ${
                      active
                        ? 'bg-slate-900 text-white border-slate-900'
                        : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                    }`}>
                    <span className={`h-1.5 w-1.5 rounded-full ${
                      b.status === 'done' ? 'bg-emerald-500'
                        : b.status === 'running' || b.status === 'pending' ? 'bg-amber-400 animate-pulse'
                        : b.status === 'partial' ? 'bg-amber-500'
                        : 'bg-red-500'
                    }`} />
                    <span className="max-w-[140px] truncate">{b.name || b.id.slice(0, 8)}</span>
                    <span className="text-[10px] opacity-70">{b.completed}/{b.total}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {batchData && mode === 'composer' && (
          <button onClick={() => setMode('batch')}
            className="text-xs font-semibold text-emerald-700 hover:underline">
            Back to active batch ({batchData.name}) →
          </button>
        )}
      </div>

      {/* ===================== COMPOSER MODE ===================== */}
      {mode === 'composer' && (
        <div className="space-y-4">
          {/* Input method selector + uploader */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
              <div>
                <h2 className="text-sm font-bold text-white flex items-center gap-2">
                  <Layers size={15} className="text-indigo-400" />
                  Add Multiple URLs
                </h2>
                <p className="text-[11px] text-slate-400">
                  Paste URLs manually, upload a CSV, or upload an Excel workbook — or combine all three into one batch.
                </p>
              </div>
              <div className="flex gap-1 bg-slate-950 p-1 rounded-xl border border-slate-800 text-[11px] font-bold">
                {[
                  { k: 'manual', label: 'Manual URLs',   icon: FileText },
                  { k: 'csv',    label: 'Upload CSV',    icon: Upload },
                  { k: 'excel',  label: 'Upload Excel',  icon: FileSpreadsheet },
                ].map(t => (
                  <button key={t.k} onClick={() => setInputTab(t.k)}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg transition ${
                      inputTab === t.k ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-white'
                    }`}>
                    <t.icon size={12} /> {t.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Manual entry */}
            {inputTab === 'manual' && (
              <div className="space-y-3">
                <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
                  <input
                    value={singleUrl}
                    onChange={e => setSingleUrl(e.target.value)}
                    onKeyDown={e => e.key === 'Enter' && addSingleRow()}
                    placeholder="https://example.com/page-1"
                    className="md:col-span-2 bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-100"
                  />
                  <input
                    value={singleLabel}
                    onChange={e => setSingleLabel(e.target.value)}
                    onKeyDown={e => e.key === 'Enter' && addSingleRow()}
                    placeholder="Optional label (e.g. Store A)"
                    className="bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-100"
                  />
                  <button onClick={addSingleRow}
                    className="inline-flex items-center justify-center gap-1.5 px-3 py-2 bg-slate-800 hover:bg-slate-700 text-slate-100 rounded-xl text-xs font-bold">
                    <Plus size={13} /> Add URL
                  </button>
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-[11px] text-slate-400">
                    <span>Or paste multiple URLs (one per line, comma-separated, or <code className="text-indigo-300">url | label</code>):</span>
                  </div>
                  <textarea
                    value={manualText}
                    onChange={e => setManualText(e.target.value)}
                    rows={4}
                    placeholder={"https://example.com/product-1 | Product 1\nhttps://example.com/product-2 | Product 2\nhttps://example.com/product-3"}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs text-slate-100 font-mono"
                  />
                  <div className="flex justify-end">
                    <button onClick={addManualBulk}
                      className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold">
                      <Plus size={13} /> Add Pasted URLs to Queue
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* CSV / Excel uploader */}
            {(inputTab === 'csv' || inputTab === 'excel') && (
              <div className="space-y-3">
                <div
                  onDragOver={e => e.preventDefault()}
                  onDrop={e => {
                    e.preventDefault();
                    const f = e.dataTransfer?.files?.[0];
                    if (f) handleFileUpload(f);
                  }}
                  className="border-2 border-dashed border-slate-700 hover:border-indigo-500/70 rounded-2xl p-6 text-center bg-slate-950/50 transition cursor-pointer"
                  onClick={() => fileInputRef.current?.click()}
                >
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept={inputTab === 'csv' ? '.csv,.tsv,.txt' : '.xlsx,.xls,.xlsm'}
                    className="hidden"
                    onChange={e => {
                      const f = e.target.files?.[0];
                      if (f) handleFileUpload(f);
                      e.target.value = '';
                    }}
                  />
                  {parsingFile ? (
                    <div className="flex flex-col items-center gap-2 text-indigo-300 text-xs font-semibold">
                      <RefreshCw size={22} className="animate-spin" /> Parsing file…
                    </div>
                  ) : (
                    <div className="flex flex-col items-center gap-2">
                      {inputTab === 'csv'
                        ? <Upload size={24} className="text-emerald-400" />
                        : <FileSpreadsheet size={24} className="text-sky-400" />}
                      <div className="text-xs font-bold text-slate-200">
                        Click or drag & drop {inputTab === 'csv' ? 'a CSV / TSV / TXT file' : 'an Excel (.xlsx / .xls) workbook'}
                      </div>
                      <div className="text-[11px] text-slate-400">
                        Automatically detects URL & label columns (supports headerless lists too).
                      </div>
                    </div>
                  )}
                </div>

                <label className="inline-flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer">
                  <input type="checkbox" checked={replaceOnImport}
                    onChange={e => setReplaceOnImport(e.target.checked)} className="accent-indigo-500" />
                  Replace existing queue on upload (otherwise appends)
                </label>

                {parseMeta && (
                  <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 space-y-2 text-[11px]">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-slate-200">
                        Parsed <span className="text-emerald-400">{parseMeta.filename}</span>: {parseMeta.valid_count} valid URL(s)
                        {parseMeta.skipped_count > 0 && ` · ${parseMeta.skipped_count} row(s) skipped`}
                      </span>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                      {parseMeta.sheets?.length > 0 && (
                        <label className="flex flex-col gap-1">
                          <span className="text-[10px] uppercase text-slate-500 font-bold">Excel Sheet</span>
                          <select
                            value={parseMeta.selected_sheet || ''}
                            onChange={e => uploadedFile && handleFileUpload(uploadedFile, { sheet_name: e.target.value })}
                            className="bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-slate-200">
                            {parseMeta.sheets.map(s => <option key={s} value={s}>{s}</option>)}
                          </select>
                        </label>
                      )}
                      {parseMeta.columns?.length > 0 && (
                        <>
                          <label className="flex flex-col gap-1">
                            <span className="text-[10px] uppercase text-slate-500 font-bold">URL Column</span>
                            <select
                              value={parseMeta.url_column || ''}
                              onChange={e => uploadedFile && handleFileUpload(uploadedFile, {
                                sheet_name: parseMeta.selected_sheet,
                                url_column: e.target.value,
                                label_column: parseMeta.label_column,
                              })}
                              className="bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-slate-200">
                              {parseMeta.columns.map(c => <option key={c} value={c}>{c}</option>)}
                            </select>
                          </label>
                          <label className="flex flex-col gap-1">
                            <span className="text-[10px] uppercase text-slate-500 font-bold">Label Column (optional)</span>
                            <select
                              value={parseMeta.label_column || ''}
                              onChange={e => uploadedFile && handleFileUpload(uploadedFile, {
                                sheet_name: parseMeta.selected_sheet,
                                url_column: parseMeta.url_column,
                                label_column: e.target.value,
                              })}
                              className="bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-slate-200">
                              <option value="">(none)</option>
                              {parseMeta.columns.map(c => <option key={c} value={c}>{c}</option>)}
                            </select>
                          </label>
                        </>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Staged URL Queue */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-bold text-white">
                URL Queue · <span className="text-emerald-400">{queue.length}</span> URL(s) ready
              </div>
              {queue.length > 0 && (
                <button onClick={() => { setQueue([]); setEditingQueueIdx(null); }}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-300">
                  <Trash2 size={11} /> Clear queue
                </button>
              )}
            </div>

            {queue.length === 0 ? (
              <div className="border border-dashed border-slate-800 rounded-xl p-6 text-center text-xs text-slate-500">
                No URLs queued yet. Add URLs manually or upload a CSV / Excel file above.
              </div>
            ) : (
              <div className="max-h-72 overflow-auto divide-y divide-slate-800/70 border border-slate-800 rounded-xl bg-slate-950/50">
                {queue.map((item, idx) => (
                  <div key={item.id} className="p-2.5 space-y-2">
                    <div className="flex items-center gap-2 text-xs">
                      <span className="text-[10px] font-mono text-slate-500 w-6">#{idx + 1}</span>
                      <input
                        value={item.label}
                        onChange={e => setQueue(prev => prev.map((q, i) => i === idx ? { ...q, label: e.target.value } : q))}
                        placeholder="Label"
                        className="w-32 bg-slate-900 border border-slate-800 rounded-lg px-2 py-1 text-[11px] text-slate-200"
                      />
                      <input
                        value={item.url}
                        onChange={e => setQueue(prev => prev.map((q, i) => i === idx ? { ...q, url: e.target.value } : q))}
                        className="flex-1 bg-slate-900 border border-slate-800 rounded-lg px-2 py-1 text-[11px] font-mono text-indigo-300"
                      />
                      <button
                        onClick={() => setEditingQueueIdx(editingQueueIdx === idx ? null : idx)}
                        className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[10px] font-bold border ${
                          item.customRender
                            ? 'bg-indigo-600/20 border-indigo-500 text-indigo-300'
                            : 'bg-slate-900 border-slate-700 text-slate-400 hover:text-white'
                        }`}
                        title="Override render parameters for this URL">
                        <SlidersHorizontal size={10} />
                        {item.customRender ? 'Custom' : 'Params'}
                      </button>
                      <button
                        onClick={() => setQueue(prev => prev.filter((_, i) => i !== idx))}
                        className="p-1 text-slate-500 hover:text-red-400">
                        <Trash2 size={13} />
                      </button>
                    </div>
                    {editingQueueIdx === idx && (
                      <div className="pl-8 pt-1 space-y-2">
                        <div className="flex items-center justify-between text-[10px] text-slate-400">
                          <span>Custom render overrides for this URL (inherits batch defaults if unset)</span>
                          {item.customRender && (
                            <button
                              onClick={() => setQueue(prev => prev.map((q, i) => i === idx ? { ...q, customRender: null } : q))}
                              className="text-red-400 hover:underline">
                              Reset to batch defaults
                            </button>
                          )}
                        </div>
                        <RenderOptions
                          value={item.customRender || render}
                          onChange={val => setQueue(prev => prev.map((q, i) => i === idx ? { ...q, customRender: val } : q))}
                        />
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Shared Batch Parameters + Launch */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <label className="flex flex-col gap-1">
                <span className="text-[10px] uppercase tracking-wider text-slate-500 font-bold">Batch name</span>
                <input
                  value={batchName}
                  onChange={e => setBatchName(e.target.value)}
                  placeholder={`Batch (${queue.length || 'N'} URLs)`}
                  className="bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-slate-200"
                />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[10px] uppercase tracking-wider text-slate-500 font-bold">
                  Parallel jobs (concurrency: {concurrency})
                </span>
                <input
                  type="range" min={1} max={10} value={concurrency}
                  onChange={e => setConcurrency(+e.target.value)}
                  className="accent-emerald-500 mt-2"
                />
              </label>
              <div className="flex flex-col gap-1">
                <span className="text-[10px] uppercase tracking-wider text-slate-500 font-bold">Formats & Content</span>
                <div className="flex flex-wrap items-center gap-3 pt-1">
                  {['markdown', 'html', 'links'].map(f => (
                    <label key={f} className="inline-flex items-center gap-1.5 cursor-pointer text-[11px] text-slate-300">
                      <input type="checkbox" checked={formats.includes(f)}
                        onChange={() => toggleFormat(f)} className="accent-indigo-500" />
                      {f}
                    </label>
                  ))}
                  <label className="inline-flex items-center gap-1.5 cursor-pointer text-[11px] text-slate-300">
                    <input type="checkbox" checked={onlyMain}
                      onChange={e => setOnlyMain(e.target.checked)} className="accent-emerald-500" />
                    main only
                  </label>
                </div>
              </div>
            </div>

            <RenderOptions value={render} onChange={setRender} />

            <div className="flex items-center justify-between pt-1">
              <div className="text-[11px] text-slate-400">
                Runs up to <b className="text-slate-200">{concurrency}</b> URL jobs concurrently in the background. Each URL gets its own page & card.
              </div>
              <button
                onClick={launchBatch}
                disabled={launching || queue.length === 0}
                className="inline-flex items-center gap-2 px-5 py-2.5 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold shadow">
                {launching ? <RefreshCw size={14} className="animate-spin" /> : <Play size={14} />}
                {launching ? 'Launching…' : `Run ${queue.length || 0} Scrape Job(s)`}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ===================== ACTIVE BATCH MODE ===================== */}
      {mode === 'batch' && batchData && (
        <div className="space-y-4">
          {/* Batch Summary Header */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2 flex-wrap">
                  <h2 className="text-sm font-bold text-white">{batchData.name}</h2>
                  <StatusBadge status={batchData.status} />
                  <span className="text-[10px] font-mono text-slate-500">#{batchData.id.slice(0, 8)}</span>
                </div>
                <div className="text-[11px] text-slate-400 flex flex-wrap gap-3">
                  <span>Total: <b className="text-slate-200">{batchData.total}</b></span>
                  <span>Done: <b className="text-emerald-400">{batchData.completed}</b></span>
                  <span>Running: <b className="text-amber-300">{batchData.running}</b></span>
                  <span>Pending: <b className="text-slate-300">{batchData.pending}</b></span>
                  <span>Failed: <b className="text-red-400">{batchData.failed}</b></span>
                  <span>Concurrency: <b className="text-indigo-300">{batchData.concurrency}×</b></span>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {(batchData.running > 0 || batchData.pending > 0) && (
                  <button onClick={handleCancelBatch}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] font-bold">
                    <Ban size={12} /> Cancel pending
                  </button>
                )}
                {batchData.jobs.some(j => j.status === 'error' || j.status === 'cancelled') && (
                  <button onClick={handleRetryFailed}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-white text-[11px] font-bold">
                    <RotateCcw size={12} /> Retry failed
                  </button>
                )}
                <DownloadBar
                  rows={batchExportRows}
                  columns={['url', 'label', 'status', 'title', 'sections_count', 'links_count', 'markdown_chars', 'duration_ms', 'cached', 'engine', 'error']}
                  filename={`batch_${batchData.id.slice(0, 8)}`}
                  disabled={batchExportRows.length === 0}
                  notify={notify}
                />
              </div>
            </div>

            <div className="h-2 bg-slate-800 rounded-full overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-emerald-500 to-indigo-500 transition-all duration-300"
                style={{ width: `${Math.round((batchData.progress || 0) * 100)}%` }}
              />
            </div>
          </div>

          {/* ---------- SUB-VIEW 1: URL CARDS GRID ---------- */}
          {!selectedJobId && (
            <div className="space-y-3">
              {/* Filters */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1 text-[11px]">
                  {[
                    { k: 'all',     label: `All (${batchData.total})` },
                    { k: 'done',    label: `Done (${batchData.completed})` },
                    { k: 'running', label: `Running (${batchData.running})` },
                    { k: 'pending', label: `Pending (${batchData.pending})` },
                    { k: 'error',   label: `Failed (${batchData.failed})` },
                  ].map(f => (
                    <button key={f.k} onClick={() => setStatusFilter(f.k)}
                      className={`px-2.5 py-1 rounded-lg font-bold border transition ${
                        statusFilter === f.k
                          ? 'bg-slate-900 text-white border-slate-700'
                          : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                      }`}>
                      {f.label}
                    </button>
                  ))}
                </div>
                <div className="relative w-full sm:w-64">
                  <Search size={12} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
                  <input
                    value={searchQ}
                    onChange={e => setSearchQ(e.target.value)}
                    placeholder="Filter URL cards…"
                    className="w-full bg-white border border-slate-200 rounded-xl pl-8 pr-3 py-1.5 text-xs text-slate-800"
                  />
                </div>
              </div>

              {/* Cards grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                {filteredJobs.map((j) => {
                  const origIdx = batchData.jobs.findIndex(x => x.id === j.id);
                  return (
                    <button
                      key={j.id}
                      onClick={() => setSelectedJobId(j.id)}
                      className="text-left bg-slate-900 hover:bg-slate-900/95 border border-slate-800 hover:border-indigo-500/70 rounded-2xl p-4 space-y-2.5 transition group shadow-sm"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="text-[10px] font-mono text-slate-500">#{origIdx + 1}</span>
                            {j.label && (
                              <span className="text-[11px] font-bold text-emerald-300 truncate">{j.label}</span>
                            )}
                          </div>
                          <div className="text-xs font-semibold text-indigo-300 truncate mt-0.5" title={j.url}>
                            {j.url}
                          </div>
                        </div>
                        <StatusBadge status={j.status} />
                      </div>

                      <div className="min-h-[34px]">
                        {j.status === 'done' ? (
                          <div className="text-xs font-semibold text-slate-100 line-clamp-2">
                            {j.title || '(Untitled page)'}
                          </div>
                        ) : j.status === 'error' ? (
                          <div className="text-[11px] text-red-300 line-clamp-2">
                            {j.error || j.message}
                          </div>
                        ) : (
                          <div className="text-[11px] text-slate-400 truncate">
                            {j.message || 'Queued…'}
                          </div>
                        )}
                      </div>

                      {/* Parameter & response chips */}
                      <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                        <span className="px-1.5 py-0.5 rounded bg-slate-950 border border-slate-800 text-slate-300 font-mono">
                          {j.params?.render?.engine || 'chromium'}
                        </span>
                        <span className="px-1.5 py-0.5 rounded bg-slate-950 border border-slate-800 text-slate-400">
                          {j.params?.render?.wait_until || 'networkidle'}
                        </span>
                        {j.duration_ms != null && (
                          <span className="px-1.5 py-0.5 rounded bg-slate-950 border border-slate-800 text-slate-300">
                            {formatDuration(j.duration_ms)}
                          </span>
                        )}
                        {j.cached && (
                          <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 border border-emerald-700/50 text-emerald-300">
                            cached
                          </span>
                        )}
                      </div>

                      <div className="pt-2 border-t border-slate-800/80 flex items-center justify-between text-[11px]">
                        <span className="text-slate-400">
                          {j.status === 'done'
                            ? `${j.sections_count} sections · ${j.links_count} links · ${j.markdown_len} chars`
                            : j.status === 'running'
                              ? 'Fetching data…'
                              : 'Click to inspect parameters & output'}
                        </span>
                        <span className="text-indigo-400 font-bold group-hover:translate-x-0.5 transition">
                          Open page →
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* ---------- SUB-VIEW 2: DEDICATED PER-URL PAGE ---------- */}
          {selectedJobId && selectedSummary && (
            <div className="space-y-4">
              {/* Multi-page switcher bar */}
              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-3 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <button
                    onClick={() => setSelectedJobId(null)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold">
                    <ArrowLeft size={13} /> All URL Cards ({batchData.total})
                  </button>

                  <div className="flex items-center gap-1.5">
                    <button
                      disabled={selectedIndex <= 0}
                      onClick={() => setSelectedJobId(batchData.jobs[selectedIndex - 1].id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-200 text-xs font-bold">
                      <ChevronLeft size={13} /> Prev
                    </button>
                    <span className="text-[11px] font-mono text-slate-400 px-2">
                      Page {selectedIndex + 1} / {batchData.jobs.length}
                    </span>
                    <button
                      disabled={selectedIndex < 0 || selectedIndex >= batchData.jobs.length - 1}
                      onClick={() => setSelectedJobId(batchData.jobs[selectedIndex + 1].id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-200 text-xs font-bold">
                      Next <ChevronRight size={13} />
                    </button>
                  </div>
                </div>

                {/* Scrollable URL page tabs */}
                <div className="flex gap-1.5 overflow-x-auto pb-1">
                  {batchData.jobs.map((j, idx) => {
                    const active = j.id === selectedJobId;
                    let host = j.url;
                    try { host = new URL(j.url).hostname + new URL(j.url).pathname.slice(0, 18); } catch {}
                    return (
                      <button
                        key={j.id}
                        onClick={() => setSelectedJobId(j.id)}
                        className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-[11px] font-semibold whitespace-nowrap border transition ${
                          active
                            ? 'bg-indigo-600 text-white border-indigo-500'
                            : 'bg-slate-950 text-slate-300 border-slate-800 hover:border-slate-700'
                        }`}>
                        <span className={`h-1.5 w-1.5 rounded-full ${
                          j.status === 'done' ? 'bg-emerald-400'
                            : j.status === 'running' ? 'bg-amber-400 animate-pulse'
                            : j.status === 'error' ? 'bg-red-400'
                            : 'bg-slate-500'
                        }`} />
                        <span className="opacity-70">#{idx + 1}</span>
                        <span className="max-w-[160px] truncate">{j.label || host}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Per-URL Header + Parameters & Response Metadata */}
              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <StatusBadge status={selectedSummary.status} />
                      {selectedSummary.label && (
                        <span className="text-xs font-bold text-emerald-300">{selectedSummary.label}</span>
                      )}
                      {selectedSummary.duration_ms != null && (
                        <span className="text-[11px] text-slate-400">{formatDuration(selectedSummary.duration_ms)}</span>
                      )}
                      {selectedSummary.cached && (
                        <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 text-[10px] font-bold">cached</span>
                      )}
                    </div>
                    <a href={selectedSummary.url} target="_blank" rel="noreferrer"
                      className="inline-flex items-center gap-1.5 text-sm font-bold text-indigo-300 hover:underline break-all">
                      {selectedSummary.url} <ExternalLink size={12} />
                    </a>
                    {selectedSummary.title && (
                      <div className="text-xs text-slate-300">{selectedSummary.title}</div>
                    )}
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      onClick={() => setEditParamsOpen(x => !x)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] font-bold">
                      <SlidersHorizontal size={12} /> {editParamsOpen ? 'Hide Param Editor' : 'Edit Params & Re-run'}
                    </button>
                    <button
                      disabled={retryingJob}
                      onClick={() => handleRetrySingle(selectedJobId)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-[11px] font-bold">
                      <RotateCcw size={12} className={retryingJob ? 'animate-spin' : ''} /> Re-scrape URL
                    </button>
                  </div>
                </div>

                {/* Parameters & Response summary grid */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 pt-2 border-t border-slate-800 text-[11px]">
                  <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-3 space-y-1.5">
                    <div className="text-[10px] uppercase tracking-wider font-bold text-slate-400">Request Parameters</div>
                    <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-slate-300">
                      <div><span className="text-slate-500">Engine:</span> <span className="font-mono">{selectedSummary.params?.render?.engine || 'chromium'}</span></div>
                      <div><span className="text-slate-500">Wait until:</span> <span className="font-mono">{selectedSummary.params?.render?.wait_until || 'networkidle'}</span></div>
                      <div><span className="text-slate-500">Wait ms:</span> {selectedSummary.params?.render?.wait_ms ?? 0}</div>
                      <div><span className="text-slate-500">Timeout ms:</span> {selectedSummary.params?.render?.timeout_ms ?? 30000}</div>
                      <div><span className="text-slate-500">Stealth:</span> {String(selectedSummary.params?.render?.stealth ?? true)}</div>
                      <div><span className="text-slate-500">Use cache:</span> {String(selectedSummary.params?.render?.use_cache ?? true)}</div>
                      <div><span className="text-slate-500">Screenshot:</span> {String(selectedSummary.params?.render?.screenshot ?? false)}</div>
                      <div><span className="text-slate-500">Main only:</span> {String(selectedSummary.params?.only_main_content ?? true)}</div>
                      <div className="col-span-2"><span className="text-slate-500">Formats:</span> {(selectedSummary.params?.formats || []).join(', ')}</div>
                      {selectedSummary.params?.render?.wait_for_selector && (
                        <div className="col-span-2"><span className="text-slate-500">Wait selector:</span> <code>{selectedSummary.params.render.wait_for_selector}</code></div>
                      )}
                    </div>
                  </div>

                  <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-3 space-y-1.5">
                    <div className="text-[10px] uppercase tracking-wider font-bold text-slate-400">Response Metadata</div>
                    <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-slate-300">
                      <div><span className="text-slate-500">Job ID:</span> <span className="font-mono">{selectedSummary.id.slice(0, 12)}</span></div>
                      <div><span className="text-slate-500">HTTP status:</span> {activeJobFull?.result?.meta?.status ?? '—'}</div>
                      <div><span className="text-slate-500">Sections:</span> {selectedSummary.sections_count}</div>
                      <div><span className="text-slate-500">Links:</span> {selectedSummary.links_count}</div>
                      <div><span className="text-slate-500">Markdown size:</span> {selectedSummary.markdown_len} chars</div>
                      <div><span className="text-slate-500">Duration:</span> {formatDuration(selectedSummary.duration_ms)}</div>
                      <div className="col-span-2 truncate"><span className="text-slate-500">Final URL:</span> {activeJobFull?.result?.url || selectedSummary.url}</div>
                      <div className="col-span-2 truncate"><span className="text-slate-500">Status message:</span> {selectedSummary.message}</div>
                    </div>
                  </div>
                </div>

                {/* Inline parameter editor to re-run just this URL */}
                {editParamsOpen && (
                  <div className="pt-2 border-t border-slate-800 space-y-2">
                    <RenderOptions
                      value={retryRender || selectedSummary.params?.render || DEFAULT_RENDER}
                      onChange={setRetryRender}
                    />
                    <div className="flex justify-end">
                      <button
                        disabled={retryingJob}
                        onClick={() => handleRetrySingle(selectedJobId, retryRender)}
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold">
                        <Play size={12} /> Apply Params & Re-run This URL
                      </button>
                    </div>
                  </div>
                )}
              </div>

              {/* Per-URL Content / Result Workspace */}
              {(selectedSummary.status === 'pending' || selectedSummary.status === 'running') && (
                <div className="bg-slate-900 border border-slate-800 rounded-2xl p-10 text-center space-y-2">
                  <RefreshCw size={24} className="animate-spin text-amber-400 mx-auto" />
                  <div className="text-sm font-bold text-white">
                    {selectedSummary.status === 'running' ? 'Scraping this URL…' : 'Queued for scraping…'}
                  </div>
                  <div className="text-xs text-slate-400">{selectedSummary.message}</div>
                </div>
              )}

              {(selectedSummary.status === 'error' || selectedSummary.status === 'cancelled') && (
                <div className="bg-slate-900 border border-red-900/60 rounded-2xl p-5 space-y-2">
                  <div className="flex items-center gap-2 text-red-400 text-sm font-bold">
                    <AlertCircle size={16} />
                    {selectedSummary.status === 'cancelled' ? 'Job cancelled' : 'Scrape failed for this URL'}
                  </div>
                  {selectedSummary.error && (
                    <div className="text-xs text-red-200 bg-red-950/40 border border-red-900/50 rounded-xl p-3 font-mono whitespace-pre-wrap">
                      {selectedSummary.error}
                    </div>
                  )}
                  {selectedSummary.error_info?.hint && (
                    <div className="text-xs text-amber-300 flex items-start gap-1.5">
                      <Sparkles size={13} className="mt-0.5 shrink-0" />
                      <span><b>Hint:</b> {selectedSummary.error_info.hint}</span>
                    </div>
                  )}
                </div>
              )}

              {selectedSummary.status === 'done' && (
                loadingJob && !activeJobFull?.result?.url ? (
                  <div className="bg-slate-900 border border-slate-800 rounded-2xl p-10 text-center text-xs text-slate-400">
                    <RefreshCw size={20} className="animate-spin mx-auto mb-2 text-indigo-400" />
                    Loading scraped content for this URL…
                  </div>
                ) : (
                  <ScrapeResultWorkspace
                    key={selectedJobId}
                    result={activeJobFull?.result}
                    render={selectedSummary.params?.render || render}
                    params={selectedSummary.params}
                    notify={notify}
                    filenamePrefix={`url_${selectedIndex + 1}_extract`}
                    savedState={workspaceStates[selectedJobId]}
                    onSaveState={st => setWorkspaceStates(prev => ({ ...prev, [selectedJobId]: st }))}
                  />
                )
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
