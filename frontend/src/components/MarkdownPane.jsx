import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

/** Styled markdown viewer. Scrollable, LLM-friendly look. */
export default function MarkdownPane({ md, className = '' }) {
  return (
    <div className={`prose prose-invert prose-sm max-w-none px-4 py-3 overflow-auto bg-slate-950/60 border border-slate-800 rounded-xl ${className}`}
      style={{ maxHeight: '70vh' }}>
      <style>{`
        .prose h1 { color:#fff; font-size:1.3rem; margin-top:1rem; }
        .prose h2 { color:#c7d2fe; font-size:1.1rem; margin-top:0.9rem; }
        .prose h3 { color:#a5b4fc; font-size:1rem; margin-top:0.8rem; }
        .prose p, .prose li { color:#cbd5e1; font-size:0.78rem; line-height:1.55; }
        .prose a { color:#818cf8; }
        .prose code { background:#1e293b; color:#fbbf24; padding:0 .25rem; border-radius:3px; }
        .prose pre { background:#020617; border:1px solid #1e293b; }
        .prose table { font-size:0.75rem; }
        .prose th, .prose td { border:1px solid #334155; padding:.3rem .5rem; }
      `}</style>
      {md ? <ReactMarkdown remarkPlugins={[remarkGfm]}>{md}</ReactMarkdown>
          : <p className="text-slate-500 text-xs italic">Nothing rendered yet.</p>}
    </div>
  );
}
