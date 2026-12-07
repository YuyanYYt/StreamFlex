import { defineStore } from 'pinia'
import http from '../api/http.js'
import {
  clearLegacyToken,
  clearToken,
  readToken,
  resolveAuthAudience,
  writeToken
} from '../utils/auth-session.js'

function resolveErrorMessage(error, fallbackMessage) {
  const data = error.response?.data

  if (typeof data === 'string' && data.trim()) {
    return data
  }

  if (data?.message) {
    return data.message
  }

  return fallbackMessage
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    audience: resolveAuthAudience(typeof window !== 'undefined' ? window.location.pathname : ''),
    token: readToken(resolveAuthAudience(typeof window !== 'undefined' ? window.location.pathname : '')),
    user: null,
    loading: false,
    initialized: false,
    error: ''
  }),
  getters: {
    isAuthenticated: (state) => Boolean(state.token && state.user),
    isVip: (state) => Boolean(state.user?.vipActive),
    isAdmin: (state) => Boolean(state.user?.admin)
  },
  actions: {
    setError(message) {
      this.error = message
    },
    clearError() {
      this.error = ''
    },
    setSession(token, user) {
      const storedAudience = user?.admin ? 'admin' : 'user'
      writeToken(storedAudience, token)
      if (this.audience === storedAudience) {
        this.token = token
        this.user = user
      } else {
        this.token = readToken(this.audience)
        this.user = null
      }
      this.clearError()
    },
    clearSession(audience = this.audience) {
      clearToken(audience)
      if (audience === this.audience) {
        this.token = ''
        this.user = null
      }
      this.clearError()
    },
    handleUnauthorized(audience = this.audience) {
      this.clearSession(audience)
      this.initialized = true
    },
    async initialize(audience = resolveAuthAudience(typeof window !== 'undefined' ? window.location.pathname : '')) {
      const nextAudience = audience === 'admin' ? 'admin' : 'user'
      const audienceChanged = this.audience !== nextAudience
      clearLegacyToken()

      if (this.initialized && !audienceChanged && this.user && Boolean(this.user.admin) === (nextAudience === 'admin')) {
        return
      }

      this.audience = nextAudience
      this.token = readToken(nextAudience)

      if (audienceChanged) {
        this.user = null
      }

      if (!this.token) {
        this.user = null
        this.initialized = true
        return
      }

      const token = this.token
      const isCurrent = () => this.audience === nextAudience && this.token === token && readToken(nextAudience) === token
      try {
        const { data } = await http.get('/auth/me', { authAudience: nextAudience })
        if (!isCurrent()) return
        if ((nextAudience === 'admin' && !data.admin) || (nextAudience === 'user' && data.admin)) {
          this.clearSession(nextAudience)
          return
        }
        this.user = data
      } catch (error) {
        if (isCurrent() && [401, 403].includes(error.response?.status)) this.clearSession(nextAudience)
      } finally {
        if (this.audience === nextAudience) this.initialized = true
      }
    },
    async fetchMe() {
      const { audience, token } = this
      const { data } = await http.get('/auth/me', { authAudience: audience })
      if (this.audience === audience && this.token === token && readToken(audience) === token) this.user = data
      return data
    },
    async login(payload, { requireAdmin = false } = {}) {
      this.loading = true
      this.clearError()
      try {
        const { data } = await http.post('/auth/login', payload)
        if (requireAdmin && !data.user?.admin) {
          this.setError('这个入口仅支持管理员账号登录')
          return null
        }
        if (!requireAdmin && data.user?.admin) {
          this.setError('管理员账号请前往后台独立入口登录')
          return null
        }
        this.setSession(data.token, data.user)
        return data
      } catch (error) {
        this.setError(resolveErrorMessage(error, '登录失败，请检查邮箱和密码'))
        throw error
      } finally {
        this.loading = false
      }
    },
    async register(payload) {
      this.loading = true
      this.clearError()
      try {
        const { data } = await http.post('/auth/register', payload)
        this.setSession(data.token, data.user)
        return data
      } catch (error) {
        this.setError(resolveErrorMessage(error, '注册失败，请稍后重试'))
        throw error
      } finally {
        this.loading = false
      }
    },
    logout() {
      this.clearSession()
    }
  }
})
