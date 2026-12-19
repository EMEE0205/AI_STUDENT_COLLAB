// Thin fetch wrapper for the ACE TeamUp backend.
// Every request carries the logged-in student's identity (set by the auth layer).

export const API_URL = (import.meta.env.VITE_API_URL || window.location.origin).replace(/\/$/, '')

export class ApiError extends Error {
  constructor(status, message, detail) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

let getAuthHeaders = async () => ({})
let onUnauthorized = () => {}

export function configureApi({ headers, unauthorized }) {
  if (headers) getAuthHeaders = headers
  if (unauthorized) onUnauthorized = unauthorized
}

/** Headers that identify the logged-in student (used by the assistant's streaming request). */
export async function authHeaders() {
  return getAuthHeaders()
}

/** FastAPI returns `detail` as a string, or as a list of validation problems. */
export function messageFromDetail(detail, fallback) {
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((d) => {
        const where = Array.isArray(d.loc) ? d.loc.filter((p) => p !== 'body').join(' > ') : ''
        const msg = String(d.msg || 'is not valid').replace(/^Value error, /, '')
        return where ? `${where}: ${msg}` : msg
      })
      .join('. ')
  }
  return fallback
}

function buildUrl(path, params) {
  const url = new URL(API_URL + path)
  if (params) {
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, value)
    })
  }
  return url.toString()
}

export async function api(path, { method = 'GET', body, params } = {}) {
  let response
  try {
    response = await fetch(buildUrl(path, params), {
      method,
      headers: {
        Accept: 'application/json',
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(await getAuthHeaders()),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check that the backend is running and try again.')
  }

  if (response.status === 204) return null
  let data = null
  try {
    data = await response.json()
  } catch {
    /* not JSON */
  }
  if (!response.ok) {
    const message = messageFromDetail(data?.detail, `Something went wrong (error ${response.status}).`)
    if (response.status === 401) onUnauthorized()
    throw new ApiError(response.status, message, data?.detail)
  }
  return data
}
