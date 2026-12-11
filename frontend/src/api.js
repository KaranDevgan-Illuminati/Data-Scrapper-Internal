const BASE = '/api';

async function j(method, path, body) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body !== undefined) opts.body = JSON.stringify(body);
  const r = await fetch(BASE + path, opts);
  const rid = r.headers.get('X-Request-ID');
  if (!r.ok) {
    let detail = r.statusText, err = 'HTTPError';
    let trace = null, hint = null, kind = null;
    try {
      const body = await r.json();
      detail = body.detail || body.error || detail;
      err = body.error || err;
      trace = body.trace || null;
      hint = body.hint || null;
      kind = body.kind || null;
    } catch {}
    const tail = [hint && `hint: ${hint}`, rid && `req=${rid}`].filter(Boolean).join(' · ');
    const e = new Error(`[${err} ${r.status}] ${typeof detail === 'string' ? detail : JSON.stringify(detail)}${tail ? ' — ' + tail : ''}`);
    e.status = r.status; e.requestId = rid; e.trace = trace; e.hint = hint; e.kind = kind;
    if (trace) console.error('server trace', trace);
    throw e;
  }
  return r.json();
}

export const api = {
  health: () => j('GET', '/health'),
  scrape: (payload) => j('POST', '/scrape', payload),
  startCrawl: (payload) => j('POST', '/crawl', payload),
  getJob: (id) => j('GET', `/jobs/${id}`),
  listJobs: () => j('GET', '/jobs'),
  map: (payload) => j('POST', '/map', payload),
  search: (payload) => j('POST', '/search', payload),
  extract: (payload) => j('POST', '/extract', payload),
  detect: (payload) => j('POST', '/detect', payload),
  async parseUrlsFile(file, opts = {}) {
    const fd = new FormData();
    fd.append('file', file);
    if (opts.url_column) fd.append('url_column', opts.url_column);
    if (opts.label_column) fd.append('label_column', opts.label_column);
    if (opts.sheet_name) fd.append('sheet_name', opts.sheet_name);
    const r = await fetch(BASE + '/batch/parse-urls', { method: 'POST', body: fd });
    if (!r.ok) {
      let detail = r.statusText;
      try {
        const body = await r.json();
        detail = body.detail || body.error || detail;
      } catch {}
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }
    return r.json();
  },
  createBatch: (payload) => j('POST', '/batches', payload),
  listBatches: () => j('GET', '/batches'),
  getBatch: (id) => j('GET', `/batches/${id}`),
  cancelBatch: (id) => j('POST', `/batches/${id}/cancel`),
  retryBatchFailed: (id) => j('POST', `/batches/${id}/retry-failed`),
  retryJob: (id, payload) => j('POST', `/jobs/${id}/retry`, payload || {}),
  async download(payload) {
    const r = await fetch(BASE + '/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!r.ok) throw new Error('Export failed');
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = (payload.filename || 'illuminati_export') + '.' + payload.format;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
  clearCache: () => j('POST', '/cache/clear'),
};
