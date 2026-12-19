import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { catalog } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'

const CatalogContext = createContext({ roles: [], skills: [], levels: [], ready: false })

/** Roles, skills and level meanings never change during a session: load them once after login. */
export function CatalogProvider({ children }) {
  const { status } = useAuth()
  const [data, setData] = useState({ roles: [], skills: [], levels: [], ready: false, error: null })

  useEffect(() => {
    if (status !== 'ready') return
    let cancelled = false
    Promise.all([catalog.roles(), catalog.skills(), catalog.levels()])
      .then(([roles, skills, levels]) => !cancelled && setData({ roles, skills, levels, ready: true, error: null }))
      .catch((err) => !cancelled && setData((d) => ({ ...d, error: err.message })))
    return () => {
      cancelled = true
    }
  }, [status])

  const value = useMemo(() => data, [data])
  return <CatalogContext.Provider value={value}>{children}</CatalogContext.Provider>
}

export const useCatalog = () => useContext(CatalogContext)
