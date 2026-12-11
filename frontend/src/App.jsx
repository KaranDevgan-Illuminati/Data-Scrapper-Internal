import React, { useState } from 'react';
import { Globe, Layers, Network, Map, Search, Briefcase, Leaf } from 'lucide-react';
import { ToastProvider, useToast } from './components/Toast';
import ScrapePage from './pages/ScrapePage';
import BatchScrapePage from './pages/BatchScrapePage';
import CrawlPage from './pages/CrawlPage';
import MapPage from './pages/MapPage';
import SearchPage from './pages/SearchPage';
import JobsPage from './pages/JobsPage';

const PAGES = [
  { key: 'scrape', label: 'Scrape',       icon: Globe,     desc: 'Pick fields from one page',     comp: ScrapePage },
  { key: 'batch',  label: 'Multi-URL',    icon: Layers,    desc: 'Concurrent batch + CSV/Excel',  comp: BatchScrapePage },
  { key: 'crawl',  label: 'Crawl',        icon: Network,   desc: 'Walk a whole site',             comp: CrawlPage },
  { key: 'map',    label: 'Site map',     icon: Map,       desc: 'Discover URLs quickly',         comp: MapPage },
  { key: 'search', label: 'Search',       icon: Search,    desc: 'Web search + scrape results',   comp: SearchPage },
  { key: 'jobs',   label: 'Jobs',         icon: Briefcase, desc: 'Background job status',         comp: JobsPage },
];

function Shell() {
  const [page, setPage] = useState('scrape');
  const [openBatchId, setOpenBatchId] = useState(null);
  const notify = useToast();
  const Current = PAGES.find(p => p.key === page).comp;
  const openBatch = (batchId) => {
    setOpenBatchId(batchId);
    setPage('batch');
  };

  return (
    <div className="min-h-screen flex" style={{ background: '#f3faf4', color: '#1f2937' }}>
      <aside
        className="hidden lg:flex w-64 shrink-0 flex-col sticky top-0 h-screen"
        style={{ background: '#ffffff', borderRight: '1px solid #d7ecda' }}>
        <div className="h-16 flex items-center gap-2.5 px-5" style={{ borderBottom: '1px solid #e4f1e6' }}>
          <div className="h-9 w-9 rounded-xl flex items-center justify-center"
               style={{ background: 'linear-gradient(135deg, #10b981, #22c55e)', color: 'white' }}>
            <Leaf size={18} />
          </div>
          <div>
            <div className="text-sm font-extrabold" style={{ color: '#0f172a' }}>Illuminati</div>
            <div className="text-[10px]" style={{ color: '#6b7280' }}>Point-and-click web scraper</div>
          </div>
        </div>
        <nav className="flex-1 p-3 space-y-1">
          {PAGES.map(p => {
            const active = page === p.key;
            return (
              <button key={p.key} onClick={() => setPage(p.key)}
                className="w-full text-left flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-xs font-semibold transition"
                style={{
                  background: active ? '#e6f7ea' : 'transparent',
                  color: active ? '#065f46' : '#4b5563',
                  border: active ? '1px solid #a7f3d0' : '1px solid transparent',
                }}>
                <p.icon size={15} style={{ color: active ? '#10b981' : '#9ca3af' }} />
                <div className="flex-1">
                  <div>{p.label}</div>
                  <div className="text-[9px] font-normal" style={{ color: active ? '#059669' : '#9ca3af' }}>{p.desc}</div>
                </div>
              </button>
            );
          })}
        </nav>
        <div className="p-3 text-[10px] flex items-center gap-1.5"
             style={{ borderTop: '1px solid #e4f1e6', color: '#6b7280' }}>
          <span className="h-1.5 w-1.5 rounded-full animate-pulse" style={{ background: '#10b981' }} />
          FastAPI · Playwright · SQLite
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 backdrop-blur-md"
                style={{ background: '#ffffffd9', borderBottom: '1px solid #d7ecda' }}>
          <div className="px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <h1 className="text-sm font-bold capitalize" style={{ color: '#0f172a' }}>{page}</h1>
              <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full"
                    style={{ background: '#eaf6ec', color: '#065f46', border: '1px solid #c9e4ce' }}>v2.0</span>
            </div>
            <div className="lg:hidden flex items-center gap-1 rounded-xl p-1 overflow-auto"
                 style={{ background: '#eaf6ec' }}>
              {PAGES.map(p => {
                const active = page === p.key;
                return (
                  <button key={p.key} onClick={() => setPage(p.key)}
                    className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[10px] font-bold whitespace-nowrap"
                    style={{
                      background: active ? '#ffffff' : 'transparent',
                      color: active ? '#065f46' : '#6b7280',
                    }}>
                    <p.icon size={11} /> {p.label}
                  </button>
                );
              })}
            </div>
          </div>
        </header>
        <main className="px-4 sm:px-6 py-6 flex-1 w-full">
          <Current
            notify={notify}
            initialBatchId={page === 'batch' ? openBatchId : null}
            onOpenBatch={openBatch}
          />
        </main>
        <footer className="py-3 text-center text-[11px]"
                style={{ borderTop: '1px solid #e4f1e6', color: '#9ca3af' }}>
          Illuminati · point-and-click web scraping
        </footer>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <Shell />
    </ToastProvider>
  );
}
