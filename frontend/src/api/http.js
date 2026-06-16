import axios from 'axios'
import {
  VIEWER_STORAGE_KEY,
  clearToken,
  readToken,
  resolveAuthAudience
} from '@/utils/auth-session'

export function resolveViewerId() {
  const existing = localStorage.getItem(VIEWER_STORAGE_KEY)
  if (existing) {
    return existing
  }

  const nextId = typeof crypto !== 'undefined' && crypto.randomUUID
    ? crypto.randomUUID()
    : `viewer-${Date.now()}-${Math.random().toString(16).slice(2)}`

  localStorage.setItem(VIEWER_STORAGE_KEY, nextId)
  return nextId
}

const http = axios.create({
  baseURL: '/api',
  timeout: 12000
})

http.interceptors.request.use((config) => {
  const audience = resolveAuthAudience(typeof window !== 'undefined' ? window.location.pathname : '')
  const token = readToken(audience)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }

  config.headers['X-StreamFlex-Viewer'] = resolveViewerId()
  return config
})

http.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const audience = resolveAuthAudience(typeof window !== 'undefined' ? window.location.pathname : '')
      clearToken(audience)
      window.dispatchEvent(new CustomEvent('streamflex:unauthorized', {
        detail: { audience }
      }))
    }
    return Promise.reject(error)
  }
)

export default http
