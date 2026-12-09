import { defineStore } from 'pinia'
import http from '@/api/http'

let seekNonce = 0
let historyQueue = Promise.resolve()

export const useWatchStore = defineStore('watch', {
  state: () => ({
    activeMediaId: null,
    playbackUrl: '',
    mediaGeneration: 0,
    detailSequence: 0,
    outlineSequence: 0,
    commentsSequence: 0,
    historyWrites: 0,
    detail: null,
    comments: [],
    commentsError: '',
    commentDrafts: {},
    commentSort: 'latest',
    outline: null,
    loading: false,
    submittingComment: false,
    togglingFavorite: false,
    likingMediaIds: new Set(),
    savingHistory: false,
    likingCommentIds: [],
    deletingCommentIds: [],
    pendingViews: new Map(),
    pendingCompletions: new Map(),
    seekRequest: null
  }),
  getters: {
    togglingLike: (state) => state.likingMediaIds.has(state.activeMediaId),
    playbackDigest: (state) => state.playbackUrl.match(/^\/api\/media\/[^/]+\/stream\/[a-f0-9]{64}-([a-f0-9]{64})$/)?.[1] ?? null,
    storyPlaybackNotice: (state) => {
      if (!state.playbackUrl) return '正在确认这部影片的播放版本，请稍后再问。'
      if (/^https?:\/\//i.test(state.playbackUrl)) return '你正在播放外链原片。建库完成后刷新播放器，就可以对着同一版影片提问了。'
      return ''
    }
  },
  actions: {
    async fetchMedia(mediaId) {
      const generation = ++this.mediaGeneration
      this.activeMediaId = mediaId
      this.playbackUrl = ''
      this.detail = null
      this.comments = []
      this.commentsError = ''
      this.loading = true
      this.outline = null
      this.commentSort = 'latest'
      try {
        await Promise.all([this.fetchDetail(mediaId), this.fetchComments(mediaId)])
        if (generation === this.mediaGeneration && !this.detail?.locked) {
          this.fetchOutline(mediaId).catch(() => {})
        }
      } finally {
        if (generation === this.mediaGeneration) this.loading = false
      }
    },
    async fetchDetail(mediaId) {
      if (this.activeMediaId !== mediaId) return
      const generation = this.mediaGeneration
      const sequence = ++this.detailSequence
      const { data } = await http.get(`/media/${mediaId}`)
      if (generation === this.mediaGeneration && sequence === this.detailSequence && this.activeMediaId === mediaId) {
        this.detail = data
      }
      return data
    },
    async fetchOutline(mediaId) {
      if (this.activeMediaId !== mediaId) return
      const generation = this.mediaGeneration
      const sequence = ++this.outlineSequence
      const { data } = await http.get(`/media/${mediaId}/outline`)
      if (generation === this.mediaGeneration && sequence === this.outlineSequence && this.activeMediaId === mediaId) {
        this.outline = data
      }
      return data
    },
    async fetchComments(mediaId) {
      if (this.activeMediaId !== mediaId) return
      const generation = this.mediaGeneration
      const sequence = ++this.commentsSequence
      this.commentsError = ''
      try {
        const { data } = await http.get(`/media/${mediaId}/comments`, {
          params: { sort: this.commentSort }
        })
        if (generation !== this.mediaGeneration || sequence !== this.commentsSequence) return
        this.comments = data
        if (this.detail?.media?.id === mediaId) {
          this.detail = { ...this.detail, commentsCount: data.length }
        }
        return data
      } catch {
        if (generation === this.mediaGeneration && sequence === this.commentsSequence) {
          this.commentsError = '评论暂时无法加载'
        }
      }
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
        if (this.activeMediaId !== mediaId) return data
        this.comments = [data, ...this.comments]
        if (this.detail?.media?.id === mediaId) {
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
        if (this.activeMediaId !== mediaId) return
        // Deleting a root comment also removes its replies on the server.
        const remaining = this.comments.filter(
          (comment) => comment.id !== commentId && comment.parentId !== commentId
        )
        const removed = this.comments.length - remaining.length
        this.comments = remaining
        if (this.detail?.media?.id === mediaId) {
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

        if (this.activeMediaId !== mediaId) return data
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
        if (this.detail?.media?.id === mediaId) {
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
      if (this.likingMediaIds.has(mediaId)) {
        return null
      }
      this.likingMediaIds.add(mediaId)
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
        this.likingMediaIds.delete(mediaId)
      }
    },
    // Lets story AI citations move the player.
    requestSeek(seconds) {
      if (!Number.isFinite(seconds)) return
      seekNonce += 1
      this.seekRequest = {
        seconds: Math.max(0, seconds),
        nonce: seekNonce
      }
    },
    async trackView(mediaId) {
      if (this.pendingViews.has(mediaId)) return this.pendingViews.get(mediaId)
      const request = http.post(`/media/${mediaId}/views`).then(({ data }) => {
        if (this.detail?.media?.id === mediaId) {
          this.detail = {
            ...this.detail,
            media: { ...this.detail.media, viewCount: data.viewCount }
          }
        }
        return data
      }).finally(() => this.pendingViews.delete(mediaId))
      this.pendingViews.set(mediaId, request)
      return request
    },
    async trackCompletion(mediaId) {
      if (this.pendingCompletions.has(mediaId)) return this.pendingCompletions.get(mediaId)
      const request = http.post(`/media/${mediaId}/completions`)
        .then(({ data }) => data)
        .finally(() => this.pendingCompletions.delete(mediaId))
      this.pendingCompletions.set(mediaId, request)
      return request
    },
    async saveHistory(payload) {
      // Serialize writes so a slow old position cannot overwrite the latest seek.
      this.historyWrites += 1
      this.savingHistory = true
      const pending = historyQueue.catch(() => {}).then(() => http.post('/users/me/history', payload))
      historyQueue = pending
      try {
        await pending
      } finally {
        this.historyWrites -= 1
        this.savingHistory = this.historyWrites > 0
      }
    },
    reset() {
      this.playbackUrl = ''
      this.mediaGeneration += 1
      this.activeMediaId = null
      this.loading = false
      this.detail = null
      this.comments = []
      this.commentsError = ''
      this.commentSort = 'latest'
      this.outline = null
      this.likingCommentIds = []
      this.deletingCommentIds = []
      this.seekRequest = null
    }
  }
})
