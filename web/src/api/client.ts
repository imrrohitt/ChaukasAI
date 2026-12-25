const BASE = '/api/v1'
export const ACCESS_KEY = 'access_token'
export const REFRESH_KEY = 'refresh_token'
export const SESSION_EXPIRED = 'auth:expired'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

export function clearTokens() {
  localStorage.removeItem(ACCESS_KEY)
  localStorage.removeItem(REFRESH_KEY)
}

async function send(path: string, options: RequestInit, token: string | null) {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(`${BASE}${path}`, { ...options, headers })
  const json = await res.json().catch(() => null)
  if (!json?.success) throw new ApiError(json?.error || 'Request failed', res.status)
  return json.data
}

let refreshing: Promise<string> | null = null

function refreshAccessToken() {
  refreshing ??= send(
    '/auth/refresh',
    { method: 'POST', body: JSON.stringify({ refresh_token: localStorage.getItem(REFRESH_KEY) }) },
    null,
  )
    .then((data: { access_token: string }) => {
      localStorage.setItem(ACCESS_KEY, data.access_token)
      return data.access_token
    })
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

/** Authenticated request. An expired access token is refreshed once, then the user is signed out. */
export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const options: RequestInit = { method, body: body === undefined ? undefined : JSON.stringify(body) }
  try {
    return (await send(path, options, localStorage.getItem(ACCESS_KEY))) as T
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401 || path === '/auth/login') throw error
    let token: string
    try {
      token = await refreshAccessToken()
    } catch (refreshError) {
      if (refreshError instanceof ApiError && refreshError.status === 401) {
        clearTokens()
        window.dispatchEvent(new Event(SESSION_EXPIRED))
      }
      throw refreshError
    }
    return (await send(path, options, token)) as T
  }
}

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong'
}
