<template>
  <NotesDirectory label="观看记录 / History" title="Viewing Journal.">
    <template #sidebar>
      <nav aria-label="个人观影空间">
        <div class="sidebar-block-label">我的片库</div>
        <div class="filter-list">
          <RouterLink to="/Flex/history" class="filter-btn is-active" aria-current="page">最近观看 <span class="f-count">[{{ profileStore.history.length }}]</span></RouterLink>
          <RouterLink to="/Flex/profile?tab=favorites" class="filter-btn">我的收藏 <span aria-hidden="true">↗</span></RouterLink>
        </div>
      </nav>
      <button v-if="profileStore.history.length" class="ghost-button journal-clear" type="button"
        :disabled="profileStore.clearingHistory" @click="clearAllHistory">
        {{ profileStore.clearingHistory ? '清空中…' : '清空观看记录' }}
      </button>
    </template>
    <section class="viewing-journal" aria-label="最近观看">
      <div v-if="profileStore.historyLoading" class="page-status">正在加载观看记录...</div>

      <div v-else-if="profileStore.history.length" class="history-list">
        <article v-for="item in profileStore.history" :key="item.mediaId" class="history-card">
          <RouterLink :to="`/Flex/watch/${item.media.id}`" class="history-card__poster">
            <img :src="archivePoster(item.media)" :alt="item.media.title">
            <span class="history-card__progress">
              <span :style="{ width: `${item.progressPercent}%` }"></span>
            </span>
          </RouterLink>

          <div class="history-card__body">
            <div class="history-card__topline">
              <div>
                <p class="history-card__eyebrow">{{ item.media.year }} · {{ item.media.region }}</p>
                <h2><RouterLink :to="`/Flex/watch/${item.media.id}`">{{ item.media.title }}</RouterLink></h2>
              </div>
              <span class="status-pill">{{ Math.round(item.progressPercent) }}% 已观看</span>
            </div>
            <p class="history-card__description">{{ item.media.description }}</p>
            <p class="history-card__meta">
              上次观看 {{ formatDate(item.updatedAt) }} · 时长 {{ item.media.duration }}
            </p>
            <div class="history-card__actions">
              <RouterLink :to="`/Flex/watch/${item.media.id}`" class="primary-button">
                继续播放
              </RouterLink>
              <button
                class="ghost-button"
                type="button"
                :disabled="profileStore.removingHistoryIds.includes(item.mediaId)"
                @click="removeHistory(item.mediaId)"
              >
                {{ profileStore.removingHistoryIds.includes(item.mediaId) ? '删除中...' : '删除记录' }}
              </button>
            </div>
          </div>
        </article>
      </div>

      <div v-else class="empty-state">
        <h3>还没有观看记录</h3>
        <p>从首页或片库开始播放内容后，这里会自动保存你的进度。</p>
        <div class="history-empty-action">
          <RouterLink to="/Flex/movies" class="primary-button">探索电影片库</RouterLink>
        </div>
      </div>
    </section>
  </NotesDirectory>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
import { onMounted } from 'vue'
import { RouterLink } from 'vue-router'
import NotesDirectory from '@/components/profile/NotesDirectory.vue'
import {
  REALTIME_EVENTS,
  debounceRefresh,
  matchesUser,
  useRealtimeRefresh
} from '@/composables/useRealtimeRefresh'
import { useAuthStore } from '@/stores/auth'
import { useProfileStore } from '@/stores/profile'
import { useToastStore } from '@/stores/toast'

const authStore = useAuthStore()
const profileStore = useProfileStore()
const toastStore = useToastStore()
const refreshHistory = debounceRefresh(() => {
  profileStore.fetchHistory().catch(() => {})
})

onMounted(async () => {
  try {
    await profileStore.fetchHistory()
  } catch {
    toastStore.error('观看记录暂时无法加载，请稍后重试')
  }
})

useRealtimeRefresh((event) => {
  if (event.type === REALTIME_EVENTS.HISTORY_CHANGED && matchesUser(event, authStore.user?.id)) {
    refreshHistory()
  }
})

async function removeHistory(mediaId) {
  const shouldDelete = window.confirm('确定要删除这条观看记录吗？')
  if (!shouldDelete) {
    return
  }

  try {
    await profileStore.removeHistory(mediaId)
  } catch {
    // profileStore.removeHistory already displays toast feedback
  }
}

async function clearAllHistory() {
  const shouldClear = window.confirm('确定要清空全部观看记录吗？这个操作不可恢复。')
  if (!shouldClear) {
    return
  }

  try {
    await profileStore.clearHistory()
  } catch {
    // profileStore.clearHistory already displays toast feedback
  }
}

function formatDate(value) {
  return new Date(value).toLocaleString('zh-CN', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
}
</script>

<style scoped>
.journal-clear { justify-self: start; align-self: flex-start; font-size: 12px; }
.history-list { gap: 0; }
.history-card { grid-template-columns: minmax(168px,24%) minmax(0,1fr); padding: clamp(16px,2.4vw,30px) 0; border-radius: 0; border-top: 1px solid var(--line); gap: clamp(16px,2.8vw,38px); background: transparent; }
.history-card:last-child { border-bottom: 1px solid var(--line); }
.history-card__poster { border-radius: 4px; border: 1px solid var(--line); align-self: center; background: #202225; }
.history-card__poster img { transition: transform .45s cubic-bezier(.22,1,.36,1); }
.history-card__poster:hover img { transform: scale(1.04); }
.history-card__progress { height: 3px; }
.history-card__progress span { background: #22c55e; }
.history-card__body { gap: 7px; }
.history-card__eyebrow, .history-card__meta { font: 12px/1.6 var(--font-mono,ui-monospace,monospace); color: var(--muted); font-variant-numeric: tabular-nums; }
.history-card__description { font-size: 14px; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
.history-card__topline h2 { font-family: var(--font-display); font-size: clamp(18px,2.1vw,26px); font-weight: 650; letter-spacing: -0.025em; }
.history-card__topline h2 a:hover { color: var(--green-deep); text-decoration: underline; text-underline-offset: 3px; }
.history-card__topline .status-pill { padding: 4px 10px; border: 1px solid var(--line-strong); color: var(--green-deep); background: var(--paper-elevated); font-size: 11px; white-space: nowrap; }
.history-card__actions { margin-top: 4px; gap: 8px; }
.history-card__actions > * { min-height: 36px; padding: 6px 14px; font-size: 13px; }
.history-empty-action { margin-top: 16px; }
@media (max-width: 640px) {
  .history-card { grid-template-columns: minmax(0,1fr); }
  .history-card__topline { flex-flow: row wrap; }
}
</style>
