import { defineStore } from 'pinia'
import http from '../api/http.js'
import { queueHistoryRequest } from '../api/history.js'
import { checkoutVip } from '../api/vip-checkout.js'
import { useAuthStore } from './auth.js'
import { useToastStore } from './toast.js'

async function historyReader() {
  const auth = useAuthStore()
  // A protected deep link can mount while the initial /auth/me is still in flight.
  if (auth.audience === 'user' && auth.token && !auth.user) await auth.initialize('user')
  return auth.viewerSession
}

export const useProfileStore = defineStore('profile', {
  state: () => ({
    profile: null,
    favorites: [],
    history: [],
    historySession: null,
    loading: false,
    historyLoading: false,
    removingHistoryIds: [],
    clearingHistory: false,
    activatingVip: false,
    savingProfile: false,
    saveError: ''
  }),
  actions: {
    reset() {
      this.profile = null
      this.favorites = []
      this.history = []
      this.historySession = null
      this.saveError = ''
    },
    async fetchProfile() {
      this.loading = true
      try {
        const session = await historyReader()
        const response = await queueHistoryRequest(session, config => http.get('/users/me/profile', config))
        if (!response || !session.isCurrent()) return
        const { data } = response
        this.profile = data
        this.favorites = data.favorites || []
        this.historySession = session
        this.history = data.continueWatching || []
        return data
      } finally {
        this.loading = false
      }
    },
    async fetchFavorites() {
      const { data } = await http.get('/users/me/favorites')
      this.favorites = data
      return data
    },
    async fetchHistory() {
      this.historyLoading = true
      try {
        const session = await historyReader()
        const response = await queueHistoryRequest(session, config => http.get('/users/me/history', config))
        if (!response || !session.isCurrent()) return
        const { data } = response
        this.historySession = session
        this.applyHistory(data)
        return data
      } finally {
        this.historyLoading = false
      }
    },
    async updateProfile(payload) {
      const authStore = useAuthStore()
      const toastStore = useToastStore()
      this.savingProfile = true
      this.saveError = ''
      try {
        const { data } = await http.put('/users/me/profile', payload)
        if (this.profile) {
          this.profile = {
            ...this.profile,
            user: data
          }
        }
        authStore.user = data
        toastStore.success('个人资料已更新')
        return data
      } catch (error) {
        this.saveError = error.response?.data?.message || '个人资料保存失败，请稍后重试'
        throw error
      } finally {
        this.savingProfile = false
      }
    },
    async removeHistory(mediaId) {
      const session = this.historySession
      if (!session?.isCurrent()) return
      const toastStore = useToastStore()
      this.removingHistoryIds = [...this.removingHistoryIds, mediaId]
      try {
        await queueHistoryRequest(session, config => http.delete(`/users/me/history/${mediaId}`, config))
        if (!session.isCurrent()) return
        this.applyHistory(this.history.filter((item) => item.mediaId !== mediaId))
        toastStore.success('已删除这条观看记录', '记录已更新')
      } catch (error) {
        if (!session.isCurrent()) return
        toastStore.error(error.response?.data?.message || '删除观看记录失败，请稍后再试')
        throw error
      } finally {
        this.removingHistoryIds = this.removingHistoryIds.filter((id) => id !== mediaId)
      }
    },
    async clearHistory() {
      const session = this.historySession
      if (!session?.isCurrent()) return
      const toastStore = useToastStore()
      this.clearingHistory = true
      try {
        await queueHistoryRequest(session, config => http.delete('/users/me/history', config))
        if (!session.isCurrent()) return
        this.applyHistory([])
        toastStore.success('观看记录已清空', '记录已更新')
      } catch (error) {
        if (!session.isCurrent()) return
        toastStore.error(error.response?.data?.message || '清空观看记录失败，请稍后再试')
        throw error
      } finally {
        this.clearingHistory = false
      }
    },
    async activateVip() {
      if (this.activatingVip) return
      const authStore = useAuthStore()
      const session = authStore.viewerSession
      const toastStore = useToastStore()
      this.activatingVip = true
      try {
        const data = await checkoutVip(session, () => authStore.fetchMe())
        if (!session.isCurrent()) return
        if (this.profile) {
          this.profile = {
            ...this.profile,
            user: data
          }
        }
        toastStore.success('StreamFlex Pro 已开通', '支付成功')
        return data
      } catch (error) {
        if (!session?.isCurrent()) return
        toastStore.error(
          error.response?.data?.message || error.message || '会员支付失败，请稍后重试'
        )
        throw error
      } finally {
        this.activatingVip = false
      }
    },
    applyHistory(history) {
      this.history = history
      if (this.profile) {
        this.profile = {
          ...this.profile,
          continueWatching: history.slice(0, 3),
          overview: {
            ...this.profile.overview,
            historyCount: history.length
          }
        }
      }
    }
  }
})
