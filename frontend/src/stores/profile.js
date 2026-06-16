import { defineStore } from 'pinia'
import http from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'

export const useProfileStore = defineStore('profile', {
  state: () => ({
    profile: null,
    favorites: [],
    history: [],
    loading: false,
    historyLoading: false,
    removingHistoryIds: [],
    clearingHistory: false,
    activatingVip: false,
    savingProfile: false,
    saveError: ''
  }),
  actions: {
    async fetchProfile() {
      this.loading = true
      try {
        const { data } = await http.get('/users/me/profile')
        this.profile = data
        this.favorites = data.favorites || []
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
        const { data } = await http.get('/users/me/history')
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
      const toastStore = useToastStore()
      this.removingHistoryIds = [...this.removingHistoryIds, mediaId]
      try {
        await http.delete(`/users/me/history/${mediaId}`)
        this.applyHistory(this.history.filter((item) => item.mediaId !== mediaId))
        toastStore.success('已删除这条观看记录', '记录已更新')
      } finally {
        this.removingHistoryIds = this.removingHistoryIds.filter((id) => id !== mediaId)
      }
    },
    async clearHistory() {
      const toastStore = useToastStore()
      this.clearingHistory = true
      try {
        await http.delete('/users/me/history')
        this.applyHistory([])
        toastStore.success('观看记录已清空', '记录已更新')
      } finally {
        this.clearingHistory = false
      }
    },
    async activateVip() {
      const authStore = useAuthStore()
      this.activatingVip = true
      try {
        const { data } = await http.post('/users/me/vip/activate')
        if (this.profile) {
          this.profile = {
            ...this.profile,
            user: data
          }
        }
        authStore.user = data
        return data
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
