import { defineStore } from 'pinia'
import http from '@/api/http'

let seekNonce = 0

export const useWatchStore = defineStore('watch', {
  state: () => ({
    detail: null,
    comments: [],
    commentSort: 'latest',
    outline: null,
    danmaku: [],
    loading: false,
    submittingComment: false,
    togglingFavorite: false,
    togglingLike: false,
    sendingDanmaku: false,
    savingHistory: false,
    likingCommentIds: [],
    deletingCommentIds: [],
    trackingView: false,
    trackingCompletion: false,
    seekRequest: null,
    playbackSecond: 0
  }),
  actions: {
    async fetchMedia(mediaId) {
      this.loading = true
      this.outline = null
      this.playbackSecond = 0
      this.danmaku = []
      this.commentSort = 'latest'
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
      // AI outline and danmaku are enhancements: the page works without them.
      this.fetchOutline(mediaId).catch(() => {})
      this.fetchDanmaku(mediaId).catch(() => {})
    },
    async fetchDetail(mediaId) {
      const { data } = await http.get(`/media/${mediaId}`)
      this.detail = data
      return data
    },
    async fetchOutline(mediaId) {
      const { data } = await http.get(`/media/${mediaId}/outline`)
      if (this.detail?.media?.id === mediaId) {
        this.outline = data
      }
      return data
    },
    async fetchDanmaku(mediaId) {
      const { data } = await http.get(`/media/${mediaId}/danmaku`)
      if (this.detail?.media?.id === mediaId) {
        this.danmaku = data
      }
      return data
    },
    async fetchComments(mediaId) {
      const { data } = await http.get(`/media/${mediaId}/comments`, {
        params: { sort: this.commentSort }
      })
      this.comments = data
      if (this.detail) {
        this.detail = {
          ...this.detail,
          commentsCount: data.length
        }
      }
      return data
    },
    async setCommentSort(mediaId, sort) {
      if (this.commentSort === sort) {
        return
      }
      this.commentSort = sort
      await this.fetchComments(mediaId)
    },
    async submitComment(mediaId, content, parentId = null) {
      this.submittingComment = true
      try {
        const { data } = await http.post(`/media/${mediaId}/comments`, {
          content,
          parentId: parentId || undefined
        })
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
        // Deleting a root comment also removes its replies on the server.
        const remaining = this.comments.filter(
          (comment) => comment.id !== commentId && comment.parentId !== commentId
        )
        const removed = this.comments.length - remaining.length
        this.comments = remaining
        if (this.detail) {
          this.detail = {
            ...this.detail,
            commentsCount: Math.max(0, this.detail.commentsCount - removed)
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
    async toggleLike(mediaId, shouldLike) {
      if (this.togglingLike) {
        return null
      }
      this.togglingLike = true
      try {
        const { data } = shouldLike
          ? await http.post(`/media/${mediaId}/likes`)
          : await http.delete(`/media/${mediaId}/likes`)
        if (this.detail?.media?.id === mediaId) {
          this.detail = {
            ...this.detail,
            liked: data.liked,
            likeCount: data.likeCount
          }
        }
        return data
      } finally {
        this.togglingLike = false
      }
    },
    async sendDanmaku(mediaId, payload) {
      this.sendingDanmaku = true
      try {
        const { data } = await http.post(`/media/${mediaId}/danmaku`, payload)
        this.receiveDanmaku(data)
        return data
      } finally {
        this.sendingDanmaku = false
      }
    },
    receiveDanmaku(item) {
      if (!item || this.detail?.media?.id !== item.mediaId) {
        return
      }
      if (this.danmaku.some((existing) => existing.id === item.id)) {
        return
      }
      this.danmaku = [...this.danmaku, item].sort((left, right) => left.timeSeconds - right.timeSeconds)
      this.detail = {
        ...this.detail,
        danmakuCount: (this.detail.danmakuCount || 0) + 1
      }
    },
    // Lets any component (AI outline, story AI citations) move the player.
    requestSeek(seconds) {
      seekNonce += 1
      this.seekRequest = {
        seconds: Math.max(0, Number(seconds) || 0),
        nonce: seekNonce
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
      this.commentSort = 'latest'
      this.outline = null
      this.danmaku = []
      this.likingCommentIds = []
      this.deletingCommentIds = []
      this.trackingView = false
      this.trackingCompletion = false
      this.seekRequest = null
      this.playbackSecond = 0
    }
  }
})
