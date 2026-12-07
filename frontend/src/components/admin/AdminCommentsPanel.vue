<template>
  <section class="content-card admin-panel admin-comments-panel">
    <SectionHeader
      :title="selectedMediaId ? '视频评论审核' : '评论管理'"
      :description="selectedMediaId ? '集中查看并处理该视频下的评论。' : '选择一个视频，进入独立评论审核页。'"
    >
      <template #action>
        <div class="admin-comments-panel__header-actions">
          <button
            v-if="selectedMediaId"
            class="ghost-button"
            type="button"
            @click="backToCards"
          >
            <i class="fa-solid fa-chevron-left"></i>
            返回视频列表
          </button>
          <button class="ghost-button" type="button" :disabled="adminStore.commentsLoading" @click="loadCurrentView">
            {{ adminStore.commentsLoading ? '刷新中...' : selectedMediaId ? '刷新评论' : '刷新列表' }}
          </button>
        </div>
      </template>
    </SectionHeader>

    <div class="admin-toolbar admin-comments-panel__filters">
      <label class="admin-field">
        <span>搜索评论</span>
        <input
          v-model="filters.keyword"
          type="text"
          :placeholder="selectedMediaId ? '用户昵称 / 评论内容' : '视频标题 / 用户昵称 / 评论内容'"
        >
      </label>

      <label class="admin-field admin-comments-panel__status">
        <span>评论状态</span>
        <select v-model="filters.status">
          <option value="">全部</option>
          <option value="VISIBLE">仅可见</option>
          <option value="HIDDEN">仅隐藏</option>
        </select>
      </label>

      <div class="admin-toolbar__actions">
        <button class="ghost-button" type="button" @click="applyFilter">查询</button>
        <button class="ghost-button" type="button" @click="resetFilter">重置</button>
      </div>
    </div>

    <div v-if="adminStore.commentsLoading && !adminStore.commentsPage.items.length" class="page-status">
      {{ selectedMediaId ? '正在加载该视频评论...' : '正在加载视频评论列表...' }}
    </div>

    <template v-else-if="selectedMediaId">
      <article class="admin-comment-media-card admin-comment-media-card--detail">
        <div class="admin-comment-media-card__poster">
          <img v-if="selectedVideo" :src="archivePoster(selectedVideo)" :alt="selectedVideo.title" loading="lazy" decoding="async">
          <i v-else class="fa-regular fa-circle-play"></i>
        </div>
        <div class="admin-comment-media-card__body">
          <span>视频内容</span>
          <h3>{{ selectedVideo?.title || '所选视频' }}</h3>
          <p>{{ mediaMeta(selectedVideo) }}</p>
        </div>
        <strong class="admin-comment-media-card__count">{{ adminStore.commentsPage.total }} 条评论</strong>
      </article>

      <div class="admin-table admin-table--comments admin-comments-panel__detail-list">
        <article
          v-for="comment in adminStore.commentsPage.items"
          :key="comment.id"
          class="admin-table__row"
          :class="{ 'admin-table__row--hidden': comment.status === 'HIDDEN' }"
        >
          <div class="admin-table__main">
            <h3>
              {{ comment.nickname }}
              <span class="status-pill" :class="comment.status === 'HIDDEN' ? 'status-pill--danger' : 'status-pill--vip'">
                {{ statusLabel(comment.status) }}
              </span>
            </h3>
            <p>{{ comment.content }}</p>
          </div>

          <div class="admin-table__meta">
            <span>{{ comment.likeCount }} 点赞</span>
            <span>{{ formatDateTime(comment.createdAt) }}</span>
          </div>

          <div class="admin-table__actions">
            <button
              class="ghost-button"
              type="button"
              :disabled="adminStore.updatingCommentIds.includes(comment.id)"
              @click="toggleCommentStatus(comment)"
            >
              {{ adminStore.updatingCommentIds.includes(comment.id)
                ? '处理中...'
                : comment.status === 'HIDDEN'
                  ? '恢复可见'
                  : '隐藏评论' }}
            </button>
            <button
              class="admin-danger-link"
              type="button"
              :disabled="adminStore.deletingCommentIds.includes(comment.id)"
              @click="removeComment(comment)"
            >
              {{ adminStore.deletingCommentIds.includes(comment.id) ? '删除中...' : '删除评论' }}
            </button>
          </div>
        </article>
      </div>

      <div v-if="!adminStore.commentsPage.items.length" class="empty-state empty-state--compact">
        <h3>当前视频没有匹配评论</h3>
        <p>可以调整搜索词或状态筛选后再查看。</p>
      </div>

      <div class="admin-pagination">
        <span>第 {{ adminStore.commentsPage.page }} 页 · 共 {{ adminStore.commentsPage.total }} 条评论</span>
        <div class="admin-pagination__actions">
          <button class="ghost-button" type="button" :disabled="adminStore.commentsPage.page <= 1" @click="changePage(-1)">上一页</button>
          <button class="ghost-button" type="button" :disabled="!adminStore.commentsPage.hasMore" @click="changePage(1)">下一页</button>
        </div>
      </div>
    </template>

    <template v-else>
      <div class="admin-comments-panel__summary">
        <span>共 {{ adminStore.commentsPage.total }} 条评论</span>
        <strong>{{ videoCards.length }} 个视频需要审核</strong>
      </div>

      <div class="admin-comment-media-grid">
        <article
          v-for="video in videoCards"
          :key="video.id"
          class="admin-comment-media-card"
          role="button"
          tabindex="0"
          @click="openMedia(video)"
          @keydown.enter.prevent="openMedia(video)"
          @keydown.space.prevent="openMedia(video)"
        >
          <div class="admin-comment-media-card__poster">
            <img :src="archivePoster(video)" :alt="video.title" loading="lazy" decoding="async">
          </div>
          <div class="admin-comment-media-card__body">
            <h3>{{ video.title }}</h3>
            <p>{{ mediaMeta(video) }}</p>
            <div class="admin-comment-media-card__stats">
              <span>{{ video.visibleCount }} 可见</span>
              <span>{{ video.hiddenCount }} 隐藏</span>
            </div>
          </div>
          <div class="admin-comment-media-card__actions">
            <strong>{{ video.commentCount }} 条评论</strong>
            <button class="ghost-button" type="button" @click.stop="openMedia(video)">审核评论</button>
          </div>
        </article>
      </div>

      <div v-if="!videoCards.length" class="empty-state empty-state--compact">
        <h3>当前没有匹配视频</h3>
        <p>可以换个关键词或状态筛选后再试试。</p>
      </div>
    </template>
  </section>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import {
  REALTIME_EVENTS,
  debounceRefresh,
  matchesMedia,
  useRealtimeRefresh
} from '@/composables/useRealtimeRefresh'
import { useAdminStore } from '@/stores/admin'
import { useToastStore } from '@/stores/toast'

const route = useRoute()
const router = useRouter()
const adminStore = useAdminStore()
const toastStore = useToastStore()

const filters = reactive({
  keyword: '',
  status: '',
  page: 1
})
const selectedVideoSnapshot = ref(null)

const selectedMediaId = computed(() => route.params.mediaId?.toString() || '')

const videoCards = computed(() => {
  const cards = new Map()
  adminStore.commentsPage.items.forEach((comment) => {
    if (!comment.mediaId) {
      return
    }

    if (!cards.has(comment.mediaId)) {
      cards.set(comment.mediaId, {
        id: comment.mediaId,
        title: comment.mediaTitle || '内容已删除',
        type: comment.mediaType || '',
        year: comment.mediaYear || 0,
        region: comment.mediaRegion || '',
        quality: comment.mediaQuality || '',
        posterUrl: comment.mediaPosterUrl || '',
        commentCount: 0,
        visibleCount: 0,
        hiddenCount: 0
      })
    }

    const card = cards.get(comment.mediaId)
    card.commentCount += 1
    if (comment.status === 'HIDDEN') {
      card.hiddenCount += 1
    } else {
      card.visibleCount += 1
    }
  })

  return [...cards.values()].sort((left, right) => right.commentCount - left.commentCount)
})

const selectedVideo = computed(() => {
  if (!selectedMediaId.value) {
    return null
  }

  const fromCurrentComments = videoCards.value.find((video) => video.id === selectedMediaId.value)
  if (fromCurrentComments) {
    return fromCurrentComments
  }

  return selectedVideoSnapshot.value?.id === selectedMediaId.value
    ? selectedVideoSnapshot.value
    : null
})

onMounted(() => {
  loadCurrentView()
})

watch(selectedMediaId, () => {
  filters.page = 1
  loadCurrentView()
})

const refreshCommentsView = debounceRefresh(() => {
  Promise.allSettled([loadCurrentView(), adminStore.fetchDashboard()])
})

useRealtimeRefresh((event) => {
  if (event.type === REALTIME_EVENTS.COMMENTS_CHANGED || event.type === REALTIME_EVENTS.MEDIA_CHANGED) {
    if (!selectedMediaId.value || matchesMedia(event, selectedMediaId.value)) {
      refreshCommentsView()
    }
  }
})

function loadCurrentView() {
  return selectedMediaId.value ? loadSelectedComments() : loadVideoCards()
}

function loadVideoCards() {
  return adminStore.fetchComments({
    keyword: filters.keyword || undefined,
    status: filters.status || undefined,
    page: 1,
    pageSize: 200
  }).catch(() => {
    toastStore.error('评论视频列表加载失败')
  })
}

function loadSelectedComments() {
  return adminStore.fetchComments({
    keyword: filters.keyword || undefined,
    mediaId: selectedMediaId.value,
    status: filters.status || undefined,
    page: filters.page,
    pageSize: 12
  }).catch(() => {
    toastStore.error('该视频评论加载失败')
  })
}

function openMedia(video) {
  selectedVideoSnapshot.value = video
  router.replace({
    name: 'admin-comments',
    params: {
      mediaId: video.id
    }
  })
}

function backToCards() {
  selectedVideoSnapshot.value = null
  router.replace({
    name: 'admin-comments'
  })
}

function applyFilter() {
  filters.page = 1
  loadCurrentView()
}

function resetFilter() {
  filters.keyword = ''
  filters.status = ''
  filters.page = 1
  loadCurrentView()
}

function changePage(step) {
  filters.page = Math.max(1, filters.page + step)
  loadSelectedComments()
}

async function toggleCommentStatus(comment) {
  const nextStatus = comment.status === 'HIDDEN' ? 'VISIBLE' : 'HIDDEN'

  try {
    await adminStore.updateCommentStatus(comment.id, nextStatus)
    toastStore.success(nextStatus === 'HIDDEN' ? '评论已隐藏' : '评论已恢复可见')
    await Promise.allSettled([loadCurrentView(), adminStore.fetchDashboard()])
  } catch (error) {
    toastStore.error(error.message || '评论状态更新失败')
  }
}

async function removeComment(comment) {
  const shouldDelete = window.confirm(`确定要删除来自 ${comment.nickname} 的这条评论吗？`)
  if (!shouldDelete) {
    return
  }

  try {
    await adminStore.deleteComment(comment.id)
    toastStore.success('评论已删除')
    await Promise.allSettled([loadCurrentView(), adminStore.fetchDashboard()])
  } catch (error) {
    toastStore.error(error.message || '删除评论失败')
  }
}

function statusLabel(value) {
  return value === 'HIDDEN' ? '已隐藏' : '可见'
}

function typeLabel(value) {
  return value === 'series' ? '剧集' : '电影'
}

function mediaMeta(video) {
  if (!video) {
    return '视频内容'
  }

  return [
    video.type ? typeLabel(video.type) : '',
    video.year || '',
    video.region || '',
    video.quality || ''
  ].filter(Boolean).join(' · ') || '视频内容'
}

function formatDateTime(value) {
  if (!value) {
    return '刚刚'
  }
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  }).format(new Date(value))
}
</script>

<style scoped>
.admin-comments-panel__header-actions {
  display: flex;
  align-items: center;
  gap: 0.7rem;
}

.admin-comments-panel__filters {
  flex-wrap: wrap;
}

.admin-comments-panel__status {
  max-width: 280px;
}

.admin-comments-panel__summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  margin-bottom: 1rem;
  color: var(--text-soft);
}

.admin-comments-panel__summary strong {
  color: var(--text-main);
}

.admin-comment-media-grid {
  display: grid;
  gap: 0;
}

.admin-comment-media-card {
  display: grid;
  grid-template-columns: clamp(96px, 13vw, 180px) minmax(0, 1fr) auto;
  gap: 1rem;
  align-items: center;
  padding: 1rem .5rem;
  border: 0;
  border-bottom: 1px solid var(--studio-line);
  background: transparent;
  cursor: pointer;
  transition: background .18s ease;
}

.admin-comment-media-card:hover,
.admin-comment-media-card:focus-visible {
  background: #e9e7e0;
}

.admin-comment-media-card--detail {
  margin-bottom: 1rem;
  cursor: default;
}

.admin-comment-media-card--detail:hover {
  background: transparent;
}

.admin-comment-media-card__poster {
  width: 100%;
  aspect-ratio: 16 / 9;
  display: grid;
  place-items: center;
  overflow: hidden;
  border-radius: 2px;
  background: var(--studio-dark);
  color: white;
  font-size: 1.5rem;
}

.admin-comment-media-card__poster img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.admin-comment-media-card__body {
  min-width: 0;
}

.admin-comment-media-card__body span {
  display: block;
  margin-bottom: 0.2rem;
  color: var(--text-soft);
  font-size: 0.82rem;
  font-weight: 800;
}

.admin-comment-media-card__body h3 {
  margin: 0;
  font-size: 1.1rem;
}

.admin-comment-media-card__body p {
  margin: 0.35rem 0 0;
  color: var(--text-soft);
}

.admin-comment-media-card__stats {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-top: 0.65rem;
}

.admin-comment-media-card__stats span,
.admin-comment-media-card__count {
  display: inline-flex;
  align-items: center;
  min-height: 2rem;
  padding: 0.35rem 0.65rem;
  border: 1px solid var(--studio-line);
  border-radius: 2px;
  color: var(--studio-muted);
  background: var(--studio-surface);
  font-size: 0.88rem;
  font-weight: 800;
}

.admin-comment-media-card__actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.admin-comment-media-card__actions strong {
  color: var(--primary-soft);
}

.admin-comments-panel__detail-list {
  margin-top: 1rem;
}

.admin-table--comments .admin-table__row {
  background: transparent;
}
.admin-table--comments .admin-table__main {
  align-items: flex-start;
}
.admin-table--comments .admin-table__main h3 {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.45rem;
}
.admin-table--comments .admin-table__row--hidden {
  padding-inline: 0.65rem;
  background: rgba(139, 53, 45, 0.05);
  box-shadow: inset 3px 0 #8b352d;
}

@media (max-width: 760px) {
  .admin-comment-media-card {
    grid-template-columns: 66px minmax(0, 1fr);
  }

  .admin-comment-media-card__poster {
    max-width: 320px;
  }

  .admin-comment-media-card__actions {
    grid-column: 1 / -1;
    justify-content: flex-start;
  }
}
</style>
