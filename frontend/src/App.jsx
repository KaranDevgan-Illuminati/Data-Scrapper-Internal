import React, { useState } from 'react';
import { Globe, Network, Map, Search, Briefcase, Zap } from 'lucide-react';
import { ToastProvider, useToast } from './components/Toast';
import ScrapePage from './pages/ScrapePage';
import CrawlPage from './pages/CrawlPage';
import MapPage from './pages/MapPage';
import SearchPage from './pages/SearchPage';
import JobsPage from './pages/JobsPage';

const PAGES = [
  { key: 'scrape', label: 'Scrape', icon: Globe, desc: 'Single URL → MD', comp: ScrapePage },
  { key: 'crawl', label: 'Crawl', icon: Network, desc: 'Recursive site walk', comp: CrawlPage },
  { key: 'map', label: 'Map', icon: Map, desc: 'Fast URL discovery', comp: MapPage },
  { key: 'search', label: 'Search', icon: Search, desc: 'Web search + scrape', comp: SearchPage },
  { key: 'jobs', label: 'Jobs', icon: Briefcase, desc: 'Background status', comp: JobsPage },
];

function Shell() {
  const [page, setPage] = useState('scrape');
  const notify = useToast();
  const Current = PAGES.find(p => p.key === page).comp;

  return (
    <div className="min-h-screen flex bg-slate-950 text-slate-100">
      <aside className="hidden lg:flex w-60 shrink-0 flex-col border-r border-slate-800 bg-slate-900/60 sticky top-0 h-screen">
        <div className="h-16 flex items-center gap-2.5 px-5 border-b border-slate-800">
          <div className="h-9 w-9 rounded-xl bg-gradient-to-tr from-indigo-600 to-violet-500 flex items-center justify-center text-white">
            <Zap size={18} />
          </div>
          <div>
            <div className="text-sm font-extrabold text-white">Illuminati</div>
            <div className="text-[10px] text-slate-500">JS-aware Scraper</div>
          </div>
        </div>
        <nav className="flex-1 p-3 space-y-1">
          {PAGES.map(p => (
            <button key={p.key} onClick={() => setPage(p.key)}
              className={`w-full text-left flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-semibold transition ${page === p.key ? 'bg-indigo-600/20 text-white border border-indigo-500/40' : 'text-slate-400 hover:text-white hover:bg-slate-800/60 border border-transparent'}`}>
              <p.icon size={15} className={page === p.key ? 'text-indigo-300' : ''} />
              <div className="flex-1">
                <div>{p.label}</div>
                <div className="text-[9px] text-slate-500 font-normal">{p.desc}</div>
              </div>
            </button>
          ))}
        </nav>
        <div className="p-3 border-t border-slate-800 text-[10px] text-slate-500 flex items-center gap-1.5">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
          FastAPI · Playwright · SQLite
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="border-b border-slate-800 bg-slate-900/80 sticky top-0 z-30 backdrop-blur-md">
          <div className="px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <h1 className="text-sm font-bold text-white capitalize">{page}</h1>
              <span className="text-[10px] font-bold uppercase tracking-wider bg-slate-800 text-slate-400 border border-slate-700 px-2 py-0.5 rounded-full">v2.0</span>
            </div>
            <div className="lg:hidden flex items-center gap-1 bg-slate-800 rounded-xl p-1 overflow-auto">
              {PAGES.map(p => (
                <button key={p.key} onClick={() => setPage(p.key)}
                  className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[10px] font-bold whitespace-nowrap ${page === p.key ? 'bg-slate-900 text-white' : 'text-slate-400'}`}>
                  <p.icon size={11} /> {p.label}
                </button>
              ))}
            </div>
          </div>
        </header>
        <main className="px-4 sm:px-6 py-6 flex-1 w-full">
          <Current notify={notify} />
        </main>
        <footer className="border-t border-slate-900 bg-slate-950 py-3 text-center text-[11px] text-slate-600">
          Illuminati · JS-aware scraping toolkit · FastAPI + Playwright + React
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
