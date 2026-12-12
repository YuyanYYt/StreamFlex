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
    sessionGeneration: 0,
    user: null,
    loading: false,
    initialized: false,
    error: ''
  }),
  getters: {
    isAuthenticated: (state) => Boolean(state.token && state.user),
    isVip: (state) => Boolean(state.user?.vipActive),
    isAdmin: (state) => Boolean(state.user?.admin),
    // Keep the sampled credential in this closure, out of request bodies and stored progress.
    viewerSession(state) {
      const { token, sessionGeneration } = state
      const userId = state.user?.id
      if (state.audience !== 'user' || !token || !userId) return null
      return {
        userId,
        isCurrent: (storedToken = readToken('user')) => (
          state.audience === 'user' && state.sessionGeneration === sessionGeneration &&
          state.user?.id === userId && state.token === token && storedToken === token
        )
      }
    }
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
        this.sessionGeneration += 1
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
        this.sessionGeneration += 1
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
      const nextToken = readToken(nextAudience)
      const sessionChanged = this.audience !== nextAudience || this.token !== nextToken
      clearLegacyToken()

      if (this.initialized && !sessionChanged && this.user && Boolean(this.user.admin) === (nextAudience === 'admin')) {
        return
      }

      if (sessionChanged) {
        this.sessionGeneration += 1
        this.user = null
      }
      this.audience = nextAudience
      this.token = nextToken

      if (!this.token) {
        this.user = null
        this.initialized = true
        return
      }

      const generation = this.sessionGeneration
      const isCurrent = () => this.sessionGeneration === generation && readToken(nextAudience) === nextToken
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
        if (this.sessionGeneration === generation) this.initialized = true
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
