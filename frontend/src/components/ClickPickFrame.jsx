import React, { useEffect, useRef } from 'react';

/**
 * Render cleaned HTML in a sandboxed iframe. When pickMode=true, inject JS that:
 *  - highlights hovered element
 *  - on click: posts {type:'pick', selector} up via window.postMessage
 * Parent listens via onPick(selector).
 */
const INJECT = `
<script>
(function(){
  function cssPath(el){
    if(!(el instanceof Element)) return '';
    const parts=[];
    while(el && el.nodeType===1 && parts.length<6){
      let s=el.nodeName.toLowerCase();
      if(el.id){ s+='#'+el.id; parts.unshift(s); break; }
      const cls=(el.className||'').toString().trim().split(/\\s+/).filter(Boolean).slice(0,2);
      if(cls.length) s+='.'+cls.join('.');
      const p=el.parentNode;
      if(p){
        const sibs=Array.from(p.children).filter(c=>c.nodeName===el.nodeName);
        if(sibs.length>1) s+=':nth-of-type('+(sibs.indexOf(el)+1)+')';
      }
      parts.unshift(s);
      el=el.parentElement;
    }
    return parts.join(' > ');
  }
  let last=null;
  document.addEventListener('mouseover',e=>{
    if(last) last.style.outline='';
    last=e.target; last.style.outline='2px solid #6366f1';
  });
  document.addEventListener('click',e=>{
    e.preventDefault(); e.stopPropagation();
    const sel=cssPath(e.target);
    parent.postMessage({type:'illuminati-pick',selector:sel,text:(e.target.innerText||'').slice(0,80)},'*');
  },true);
})();
<\/script>
<style>body{cursor:crosshair !important}</style>
`;

export default function ClickPickFrame({ html, pickMode, onPick }) {
  const ref = useRef(null);
  useEffect(() => {
    function onMsg(e) {
      if (e.data?.type === 'illuminati-pick' && onPick) onPick(e.data.selector, e.data.text);
    }
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, [onPick]);
  const srcDoc = `<!doctype html><html><head><meta charset="utf-8">
    <base target="_blank">
    <style>body{font-family:system-ui,sans-serif;color:#1e293b;background:#fff;padding:12px;font-size:13px;max-width:none}</style>
    </head><body>${html || '<em>no html</em>'}${pickMode ? INJECT : ''}</body></html>`;
  return (
    <iframe ref={ref} title="preview" sandbox="allow-same-origin"
      className="w-full bg-white rounded-xl border border-slate-800"
      style={{ height: '70vh' }}
      srcDoc={srcDoc} />
  );
}
