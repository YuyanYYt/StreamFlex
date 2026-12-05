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
                <h2>{{ item.media.title }}</h2>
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

const authStore = useAuthStore()
const profileStore = useProfileStore()
const refreshHistory = debounceRefresh(() => {
  profileStore.fetchHistory().catch(() => {})
})

onMounted(async () => {
  await profileStore.fetchHistory()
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

  await profileStore.removeHistory(mediaId)
}

async function clearAllHistory() {
  const shouldClear = window.confirm('确定要清空全部观看记录吗？这个操作不可恢复。')
  if (!shouldClear) {
    return
  }

  await profileStore.clearHistory()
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
.history-card { grid-template-columns: minmax(160px,23%) minmax(0,1fr); padding: clamp(14px,2.2vw,30px) 0; border-radius: 0; border-top: 1px solid #c7c6be; gap: clamp(16px,2.8vw,40px); background: transparent; }
.history-card__poster { border-radius: 3px; align-self: center; }
.history-card__progress { height: 3px; }
.history-card__progress span { background: #22c55e; }
.history-card__body { gap: 7px; }
.history-card__eyebrow, .history-card__meta { font: 12px/1.65 var(--font-mono,ui-monospace,monospace); color: #62605a; }
.history-card__description { font-size: 14px; }
.history-card__topline h2 { font-size: clamp(18px,2.1vw,28px); }
.history-card__topline .status-pill { padding: 4px 9px; border: 1px solid #bdbdb0; color: #314338; background: transparent; font-size: 11px; white-space: nowrap; }
.history-card__actions { margin-top: 3px; gap: 8px; }
.history-card__actions > * { min-height: 34px; padding: 5px 12px; font-size: 13px; }
@media (max-width: 640px) {
  .history-card { grid-template-columns: minmax(0,1fr); }
  .history-card__topline { flex-flow: row wrap; }
}
</style>
