import { useCallback, useEffect, useRef, useState } from 'react'

/** Run an async function on mount (and when deps change). Returns { data, error, loading, reload }. */
export function useAsync(fn, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const fnRef = useRef(fn)
  fnRef.current = fn
  const run = useCallback(() => {
    let cancelled = false
    setState((s) => ({ ...s, loading: true, error: null }))
    fnRef.current()
      .then((data) => !cancelled && setState({ data, error: null, loading: false }))
      .catch((err) => !cancelled && setState({ data: null, error: err.message || 'Something went wrong', loading: false }))
    return () => {
      cancelled = true
    }
  }, [])
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => run(), deps)
  return { ...state, reload: run }
}

export function useDocumentTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} | ACE TeamUp` : 'ACE TeamUp'
  }, [title])
}
