import axios from 'axios'
import {
  VIEWER_STORAGE_KEY,
  clearToken,
  readSessionValue,
  writeSessionValue,
  readToken,
  resolveAuthAudience
} from '../utils/auth-session.js'

export function resolveViewerId() {
  const existing = readSessionValue(VIEWER_STORAGE_KEY)
  if (existing) {
    return existing
  }

  const nextId = typeof crypto !== 'undefined' && crypto.randomUUID
    ? crypto.randomUUID()
    : `viewer-${Date.now()}-${Math.random().toString(16).slice(2)}`

  writeSessionValue(VIEWER_STORAGE_KEY, nextId)
  return nextId
}

const http = axios.create({
  baseURL: '/api',
  timeout: 12000
})

http.interceptors.request.use((config) => {
  const path = (config.url || '').split('?')[0]
  const audience = path.startsWith('/admin/') ? 'admin'
    : path.startsWith('/users/me/') ? 'user' : config.authAudience || resolveAuthAudience()
  config.authAudience = audience
  if (path !== '/auth/login' && path !== '/auth/register') {
    const token = readToken(audience)
    if (config.isSessionCurrent && !config.isSessionCurrent(token)) {
      throw new axios.CanceledError('登录会话已变更')
    }
    if (token) config.headers.Authorization = `Bearer ${token}`
  }

  config.headers['X-StreamFlex-Viewer'] = resolveViewerId()
  return config
}, (error) => { throw error }, { synchronous: true })

http.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && error.config?.authAudience) {
      const audience = error.config.authAudience
      const token = readToken(audience)
      if (token && error.config.headers?.Authorization === `Bearer ${token}`) {
        clearToken(audience)
        window.dispatchEvent(new CustomEvent('streamflex:unauthorized', {
          detail: { audience }
        }))
      }
    }
    return Promise.reject(error)
  }
)

export default http
