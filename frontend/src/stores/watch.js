import { defineStore } from 'pinia'
import http from '@/api/http'

export const useWatchStore = defineStore('watch', {
  state: () => ({
    detail: null,
    comments: [],
    loading: false,
    submittingComment: false,
    togglingFavorite: false,
    savingHistory: false,
    likingCommentIds: [],
    deletingCommentIds: [],
    trackingView: false,
    trackingCompletion: false
  }),
  actions: {
    async fetchMedia(mediaId) {
      this.loading = true
      try {
        const [detailResponse, commentResponse] = await Promise.all([
          http.get(`/media/${mediaId}`),
          http.get(`/media/${mediaId}/comments`)
        ])
        this.detail = detailResponse.data
        this.comments = commentResponse.data
      } finally {
        this.loading = false
      }
    },
    async fetchDetail(mediaId) {
      const { data } = await http.get(`/media/${mediaId}`)
      this.detail = data
      return data
    },
    async fetchComments(mediaId) {
      const { data } = await http.get(`/media/${mediaId}/comments`)
      this.comments = data
      if (this.detail) {
        this.detail = {
          ...this.detail,
          commentsCount: data.length
        }
      }
      return data
    },
    async submitComment(mediaId, content) {
      this.submittingComment = true
      try {
        const { data } = await http.post(`/media/${mediaId}/comments`, { content })
        this.comments = [data, ...this.comments]
        if (this.detail) {
          this.detail = {
            ...this.detail,
            commentsCount: this.detail.commentsCount + 1
          }
        }
        return data
      } finally {
        this.submittingComment = false
      }
    },
    async deleteComment(mediaId, commentId) {
      this.deletingCommentIds = [...this.deletingCommentIds, commentId]
      try {
        await http.delete(`/media/${mediaId}/comments/${commentId}`)
        this.comments = this.comments.filter((comment) => comment.id !== commentId)
        if (this.detail) {
          this.detail = {
            ...this.detail,
            commentsCount: Math.max(0, this.detail.commentsCount - 1)
          }
        }
      } finally {
        this.deletingCommentIds = this.deletingCommentIds.filter((id) => id !== commentId)
      }
    },
    async toggleCommentLike(mediaId, commentId, shouldLike) {
      this.likingCommentIds = [...this.likingCommentIds, commentId]
      try {
        const { data } = shouldLike
          ? await http.post(`/media/${mediaId}/comments/${commentId}/likes`)
          : await http.delete(`/media/${mediaId}/comments/${commentId}/likes`)

        this.comments = this.comments.map((comment) => (
          comment.id === commentId ? data : comment
        ))
        return data
      } finally {
        this.likingCommentIds = this.likingCommentIds.filter((id) => id !== commentId)
      }
    },
    async toggleFavorite(mediaId, shouldFavorite) {
      this.togglingFavorite = true
      try {
        if (shouldFavorite) {
          await http.post(`/users/me/favorites/${mediaId}`)
        } else {
          await http.delete(`/users/me/favorites/${mediaId}`)
        }
        if (this.detail) {
          this.detail = {
            ...this.detail,
            favorited: shouldFavorite
          }
        }
      } finally {
        this.togglingFavorite = false
      }
    },
    async trackView(mediaId) {
      if (this.trackingView) {
        return null
      }
      this.trackingView = true
      try {
        const { data } = await http.post(`/media/${mediaId}/views`)
        if (this.detail?.media?.id === mediaId) {
          this.detail = {
            ...this.detail,
            media: {
              ...this.detail.media,
              viewCount: data.viewCount
            }
          }
        }
        return data
      } finally {
        this.trackingView = false
      }
    },
    async trackCompletion(mediaId) {
      if (this.trackingCompletion) {
        return null
      }
      this.trackingCompletion = true
      try {
        const { data } = await http.post(`/media/${mediaId}/completions`)
        return data
      } finally {
        this.trackingCompletion = false
      }
    },
    async saveHistory(payload) {
      this.savingHistory = true
      try {
        await http.post('/users/me/history', payload)
      } finally {
        this.savingHistory = false
      }
    },
    reset() {
      this.detail = null
      this.comments = []
      this.likingCommentIds = []
      this.deletingCommentIds = []
      this.trackingView = false
      this.trackingCompletion = false
    }
  }
})
