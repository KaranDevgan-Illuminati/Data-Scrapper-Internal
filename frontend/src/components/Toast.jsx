import React, { createContext, useCallback, useContext, useState } from 'react';
import { AlertCircle, CheckCircle2, X } from 'lucide-react';

const Ctx = createContext(null);
export const useToast = () => useContext(Ctx);

export function ToastProvider({ children }) {
  const [toast, setToast] = useState(null);
  const show = useCallback((message, type = 'success') => {
    setToast({ message, type });
    setTimeout(() => setToast(null), 3500);
  }, []);
  return (
    <Ctx.Provider value={show}>
      {children}
      {toast && (
        <div className="fixed top-5 right-5 z-[60] flex items-center gap-2.5 px-4 py-3 rounded-xl shadow-lg text-xs font-semibold border"
             style={{
               background: toast.type === 'error' ? '#fff1f2' : '#ecfdf5',
               borderColor: toast.type === 'error' ? '#fecdd3' : '#a7f3d0',
               color:       toast.type === 'error' ? '#9f1239' : '#065f46',
             }}>
          {toast.type === 'error' ? <AlertCircle size={16} /> : <CheckCircle2 size={16} />}
          <span className="max-w-xs break-words">{toast.message}</span>
          <button onClick={() => setToast(null)} className="ml-1 opacity-60 hover:opacity-100"><X size={13} /></button>
        </div>
      )}
    </Ctx.Provider>
  );
}
