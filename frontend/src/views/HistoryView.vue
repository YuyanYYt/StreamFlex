<template>
  <div class="page-stack">
    <PageHero
      title="观看记录"
      description="这里会保存你的继续观看进度，也可以手动管理和清理历史记录。"
    />

    <section class="content-card">
      <SectionHeader
        title="最近观看"
        :description="`共 ${profileStore.history.length} 条记录`"
      >
        <template #action>
          <button
            v-if="profileStore.history.length"
            class="ghost-button"
            type="button"
            :disabled="profileStore.clearingHistory"
            @click="clearAllHistory"
          >
            {{ profileStore.clearingHistory ? '清空中...' : '清空全部' }}
          </button>
        </template>
      </SectionHeader>

      <div v-if="profileStore.historyLoading" class="page-status">正在加载观看记录...</div>

      <div v-else-if="profileStore.history.length" class="history-list">
        <article v-for="item in profileStore.history" :key="item.mediaId" class="history-card">
          <RouterLink :to="`/Flex/watch/${item.media.id}`" class="history-card__poster">
            <img :src="item.media.posterUrl" :alt="item.media.title">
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
  </div>
</template>

<script setup>
import { onMounted } from 'vue'
import { RouterLink } from 'vue-router'
import PageHero from '@/components/shared/PageHero.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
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
