import { createContext, useCallback, useContext, useMemo, useRef, useState } from 'react'
import { CheckCircle2, CircleAlert, X } from 'lucide-react'

const ToastContext = createContext(null)

export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const nextId = useRef(1)

  const dismiss = useCallback((id) => setItems((list) => list.filter((t) => t.id !== id)), [])
  const push = useCallback(
    (kind, message) => {
      const id = nextId.current++
      setItems((list) => [...list, { id, kind, message }])
      setTimeout(() => dismiss(id), kind === 'error' ? 8000 : 4500)
    },
    [dismiss],
  )
  const api = useMemo(
    () => ({ success: (m) => push('success', m), error: (m) => push('error', m) }),
    [push],
  )

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="fixed z-50 bottom-20 md:bottom-6 left-1/2 -translate-x-1/2 w-[min(92vw,28rem)] space-y-2"
           role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id}
               className={`flex items-start gap-3 rounded-xl border px-4 py-3 shadow-card bg-white ${
                 t.kind === 'error' ? 'border-red-300 text-red-900' : 'border-green-300 text-green-900'}`}>
            {t.kind === 'error' ? <CircleAlert className="mt-0.5 shrink-0" size={20} aria-hidden="true" />
                                : <CheckCircle2 className="mt-0.5 shrink-0" size={20} aria-hidden="true" />}
            <p className="flex-1 text-sm">{t.message}</p>
            <button onClick={() => dismiss(t.id)} aria-label="Dismiss message"
                    className="min-h-[44px] min-w-[44px] -my-2 -mr-2 flex items-center justify-center rounded-lg hover:bg-gray-100">
              <X size={18} aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>')
  return ctx
}
