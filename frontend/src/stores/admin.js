import { defineStore } from 'pinia'
import http from '@/api/http'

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

const INDEX_POLL_INTERVAL = 1500
const INDEX_POLL_MAX_FAILURES = 6

function delay(milliseconds, signal) {
  return new Promise((resolve, reject) => {
    signal?.throwIfAborted()
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', cancel)
      resolve()
    }, milliseconds)
    function cancel() {
      clearTimeout(timer)
      reject(signal.reason)
    }
    signal?.addEventListener('abort', cancel, { once: true })
  })
}

export const useAdminStore = defineStore('admin', {
  state: () => ({
    dashboard: null,
    dashboardLoading: false,
    mediaPage: {
      total: 0,
      page: 1,
      pageSize: 10,
      hasMore: false,
      items: []
    },
    mediaLoading: false,
    mediaAnalytics: null,
    analyticsSequence: 0,
    mediaAnalyticsLoading: false,
    savingMedia: false,
    deletingMediaIds: [],
    posterUploadProgress: 0,
    videoUploadProgress: 0,
    videoIndexJob: null,
    pendingUploadId: null,
    reindexJobs: {},
    usersPage: {
      total: 0,
      page: 1,
      pageSize: 10,
      hasMore: false,
      items: []
    },
    usersLoading: false,
    updatingVipIds: [],
    updatingUserStatusIds: [],
    commentsPage: {
      total: 0,
      page: 1,
      pageSize: 12,
      hasMore: false,
      items: []
    },
    commentsSequence: 0,
    commentsLoading: false,
    updatingCommentIds: [],
    deletingCommentIds: []
  }),
  actions: {
    async fetchDashboard() {
      this.dashboardLoading = true
      try {
        const { data } = await http.get('/admin/dashboard')
        this.dashboard = data
        return data
      } finally {
        this.dashboardLoading = false
      }
    },
    async fetchMedia(params = {}) {
      this.mediaLoading = true
      try {
        const { data } = await http.get('/admin/media', { params })
        this.mediaPage = data
        return data
      } finally {
        this.mediaLoading = false
      }
    },
    async findMediaById(mediaId, params = {}) {
      const pageSize = 50
      let page = 1
      let hasMore = true

      while (hasMore) {
        const { data } = await http.get('/admin/media', {
          params: {
            sort: 'updated',
            ...params,
            page,
            pageSize
          }
        })
        const match = data.items.find((item) => item.id === mediaId)
        if (match) {
          return match
        }

        hasMore = data.hasMore
        page += 1
      }

      return null
    },
    async fetchMediaAnalytics(mediaId) {
      const sequence = ++this.analyticsSequence
      this.mediaAnalyticsLoading = true
      this.mediaAnalytics = null
      try {
        const { data } = await http.get(`/admin/media/${mediaId}/analytics`)
        if (sequence !== this.analyticsSequence) return
        this.mediaAnalytics = data
        return data
      } catch (error) {
        if (sequence === this.analyticsSequence) throw new Error(resolveErrorMessage(error, '单视频分析加载失败'))
      } finally {
        if (sequence === this.analyticsSequence) this.mediaAnalyticsLoading = false
      }
    },
    clearMediaAnalytics() {
      this.analyticsSequence += 1
      this.mediaAnalyticsLoading = false
      this.mediaAnalytics = null
    },
    async createMedia(payload) {
      this.savingMedia = true
      try {
        const { data } = await http.post('/admin/media', payload)
        return data
      } catch (error) {
        throw new Error(resolveErrorMessage(error, '创建内容失败'))
      } finally {
        this.savingMedia = false
      }
    },
    async updateMedia(mediaId, payload) {
      this.savingMedia = true
      try {
        const { data } = await http.put(`/admin/media/${mediaId}`, payload)
        return data
      } catch (error) {
        throw new Error(resolveErrorMessage(error, '更新内容失败'))
      } finally {
        this.savingMedia = false
      }
    },
    async deleteMedia(mediaId) {
      this.deletingMediaIds = [...this.deletingMediaIds, mediaId]
      try {
        await http.delete(`/admin/media/${mediaId}`)
      } catch (error) {
        throw new Error(resolveErrorMessage(error, '删除内容失败'))
      } finally {
        this.deletingMediaIds = this.deletingMediaIds.filter((id) => id !== mediaId)
      }
    },
    async uploadPoster(file) {
      const formData = new FormData()
      formData.append('file', file)
      this.posterUploadProgress = 0
      try {
        const { data } = await http.post('/admin/uploads/poster', formData, {
          headers: {
            'Content-Type': 'multipart/form-data'
          },
          timeout: 120000,
          onUploadProgress: (event) => {
            if (!event.total) {
              return
            }
            this.posterUploadProgress = Math.round((event.loaded / event.total) * 100)
          }
        })
        this.posterUploadProgress = 100
        return data
      } catch (error) {
        this.posterUploadProgress = 0
        throw new Error(resolveErrorMessage(error, '封面上传失败'))
      }
    },
    async uploadVideo(file, signal) {
      const formData = new FormData()
      formData.append('file', file)
      this.videoUploadProgress = 0
      try {
        // The file is stored first; understanding, chunking and embedding then run
        // as a background job whose stage and progress are polled below.
        const { data } = await http.post('/admin/uploads/video/jobs', formData, {
          headers: {
            'Content-Type': 'multipart/form-data'
          },
          // The transfer may take longer than ten minutes for a full-length film.
          timeout: 0,
          signal,
          onUploadProgress: (event) => {
            if (!event.total) {
              return
            }
            if (signal?.aborted) return
            // One bar for the whole upload: the transfer takes the first fifth.
            this.videoUploadProgress = Math.max(1, Math.round((event.loaded / event.total) * 20))
          }
        })
        signal?.throwIfAborted()
        this.pendingUploadId = data.jobId
        return await this.resumeUpload(data.jobId, signal)
      } catch (error) {
        signal?.throwIfAborted()
        this.clearVideoIndexJob()
        throw new Error(resolveErrorMessage(error, error.message || '视频上传失败'))
      }
    },
    async resumeUpload(jobId, signal) {
      try {
        signal?.throwIfAborted()
        this.videoUploadProgress = 20
        this.videoIndexJob = { jobId, stage: 'QUEUED', status: 'QUEUED', progress: 0 }
        const job = await this.waitForIndexJob(jobId, (current) => {
          this.videoIndexJob = current
          this.videoUploadProgress = Math.max(
            this.videoUploadProgress,
            20 + Math.round((current.progress || 0) * 0.8)
          )
        }, signal)
        if (this.pendingUploadId === jobId) this.pendingUploadId = null
        if (job.status !== 'READY' || !job.upload) {
          throw new Error(job.error || '视频解析失败，请查看任务状态')
        }
        this.videoUploadProgress = 100
        return job.upload
      } catch (error) {
        signal?.throwIfAborted()
        this.videoUploadProgress = 0
        this.videoIndexJob = null
        throw new Error(resolveErrorMessage(error, error.message || '视频上传失败'))
      }
    },
    clearVideoIndexJob() {
      this.videoIndexJob = null
      this.videoUploadProgress = 0
    },
    async waitForIndexJob(jobId, onUpdate, signal) {
      let failures = 0
      for (;;) {
        await delay(INDEX_POLL_INTERVAL, signal)
        let job
        try {
          const { data } = await http.get(`/admin/uploads/video/jobs/${jobId}`, { signal })
          if (data.jobId !== jobId) throw new Error('返回的任务号不匹配')
          job = data
          failures = 0
        } catch (error) {
          signal?.throwIfAborted()
          failures += 1
          if (failures >= INDEX_POLL_MAX_FAILURES || [401, 403, 404].includes(error.response?.status)) {
            throw new Error(resolveErrorMessage(error, '无法获取视频解析进度'))
          }
          continue
        }
        signal?.throwIfAborted()
        onUpdate?.(job)
        if (job.status === 'READY' || job.status === 'FAILED') {
          return job
        }
      }
    },
    async reindexKnowledge(mediaId, { force = false, signal } = {}) {
      let trackedJob
      try {
        // A request interrupted by navigation can already have been accepted by the server.
        const path = `/admin/media/${encodeURIComponent(mediaId)}/knowledge`
        let data
        try {
          data = (await http.get(`${path}/job`, { signal })).data
        } catch (error) {
          if (error.response?.status !== 404) throw error
        }
        signal?.throwIfAborted()
        if (!data || ['READY', 'FAILED'].includes(data.status)) {
          data = (await http.post(`${path}/reindex`, null, { params: { force }, signal })).data
        }
        signal?.throwIfAborted()
        trackedJob = data.jobId
        this.reindexJobs = { ...this.reindexJobs, [mediaId]: data }
        const job = await this.waitForIndexJob(data.jobId, (current) => {
          this.reindexJobs = { ...this.reindexJobs, [mediaId]: current }
        }, signal)
        if (job.status !== 'READY') {
          throw new Error(job.error || '知识库构建失败')
        }
        return job
      } catch (error) {
        throw new Error(resolveErrorMessage(error, error.message || '知识库构建失败'))
      } finally {
        if (trackedJob && this.reindexJobs[mediaId]?.jobId === trackedJob) delete this.reindexJobs[mediaId]
      }
    },
    async fetchKnowledge(mediaId) {
      try {
        const { data } = await http.get(`/admin/media/${mediaId}/knowledge`)
        return data
      } catch (error) {
        if (error.response?.status === 404) {
          return null
        }
        throw new Error(resolveErrorMessage(error, '知识库状态读取失败'))
      }
    },
    async fetchUsers(params = {}) {
      this.usersLoading = true
      try {
        const { data } = await http.get('/admin/users', { params })
        this.usersPage = data
        return data
      } finally {
        this.usersLoading = false
      }
    },
    async updateUserVip(userId, vipActive) {
      this.updatingVipIds = [...this.updatingVipIds, userId]
      try {
        const { data } = await http.put(`/admin/users/${userId}/vip`, { vipActive })
        return data
      } catch (error) {
        throw new Error(resolveErrorMessage(error, '会员状态更新失败'))
      } finally {
        this.updatingVipIds = this.updatingVipIds.filter((id) => id !== userId)
      }
    },
    async updateUserStatus(userId, disabled) {
      this.updatingUserStatusIds = [...this.updatingUserStatusIds, userId]
      try {
        const { data } = await http.put(`/admin/users/${userId}/status`, { disabled })
        return data
      } catch (error) {
        throw new Error(resolveErrorMessage(error, '用户状态更新失败'))
      } finally {
        this.updatingUserStatusIds = this.updatingUserStatusIds.filter((id) => id !== userId)
      }
    },
    async fetchComments(params = {}) {
      const sequence = ++this.commentsSequence
      this.commentsLoading = true
      try {
        const { data } = await http.get('/admin/comments', { params })
        if (sequence !== this.commentsSequence) return
        this.commentsPage = data
        return data
      } catch (error) {
        if (sequence === this.commentsSequence) throw new Error(resolveErrorMessage(error, '评论加载失败'))
      } finally {
        if (sequence === this.commentsSequence) this.commentsLoading = false
      }
    },
    async updateCommentStatus(commentId, status) {
      this.updatingCommentIds = [...this.updatingCommentIds, commentId]
      try {
        const { data } = await http.put(`/admin/comments/${commentId}/status`, { status })
        return data
      } catch (error) {
        throw new Error(resolveErrorMessage(error, '评论状态更新失败'))
      } finally {
        this.updatingCommentIds = this.updatingCommentIds.filter((id) => id !== commentId)
      }
    },
    async deleteComment(commentId) {
      this.deletingCommentIds = [...this.deletingCommentIds, commentId]
      try {
        await http.delete(`/admin/comments/${commentId}`)
      } catch (error) {
        throw new Error(resolveErrorMessage(error, '删除评论失败'))
      } finally {
        this.deletingCommentIds = this.deletingCommentIds.filter((id) => id !== commentId)
      }
    }
  }
})
