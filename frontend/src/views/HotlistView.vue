<template>
  <NotesDirectory label="全站热榜 / Charts" title="Screening Charts.">
    <template #sidebar>
      <nav aria-label="选择榜单">
        <div class="sidebar-block-label">榜单分类</div>
        <div class="filter-list">
          <RouterLink v-for="board in boards" :key="board.id"
            :to="{ name: 'hotlist', query: board.id === 'overall' ? {} : { board: board.id } }"
            class="filter-btn" :class="{ 'is-active': active === board.id }"
            :aria-current="active === board.id ? 'page' : undefined">
            <span>{{ board.label }}</span>
            <span v-if="rankings" class="f-count">[{{ rankings[board.id].length }}]</span>
          </RouterLink>
        </div>
      </nav>
      <div v-if="rankings?.updatedAt" class="archive-meta-card">
        <div class="archive-meta-row"><span>更新于</span><strong>{{ updated }}</strong></div>
      </div>
    </template>
    <div v-if="rankings" class="notes-list">
      <RouterLink v-for="entry in rankings[active]" :key="entry.media.id"
        class="note-row" :to="{ name: 'watch', params: { id: entry.media.id } }">
        <div class="note-row-meta">
          <span class="note-row-topic">RANK {{ String(entry.rank).padStart(2, '0') }}</span>
          <span>·</span><span>{{ entry.media.year }}</span>
          <span v-if="entry.media.genres?.length">/ {{ entry.media.genres.join(' · ') }}</span>
          <span v-if="entry.media.rating != null" class="chart-rating">{{ Number(entry.media.rating).toFixed(1) }} 分</span>
        </div>
        <div class="note-row-head">
          <h2 class="note-row-title">{{ entry.media.title }}</h2>
          <span class="note-row-cursor" aria-hidden="true">↗</span>
        </div>
        <p class="note-row-preview">{{ entry.media.description || entry.media.subtitle }}</p>
      </RouterLink>
      <p v-if="!rankings[active].length" class="empty-state">本榜暂无影片</p>
    </div>
    <div v-else class="page-status">{{ loadError || '正在更新榜单…' }}</div>
  </NotesDirectory>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import http from '@/api/http'
import NotesDirectory from '@/components/profile/NotesDirectory.vue'
import { debounceRefresh, isMediaRefreshEvent, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'

const boards = [
  { id: 'overall', label: '全站总榜' },
  { id: 'movies', label: '电影热榜' },
  { id: 'series', label: '剧集热榜' }
]
const rankings = ref(null)
const loadError = ref('')
const route = useRoute()
const active = computed(() => boards.find(board => board.id === route.query.board)?.id || 'overall')
const updated = computed(() => new Date(rankings.value.updatedAt).toLocaleDateString('zh-CN'))

async function loadRankings() {
  try {
    const { data } = await http.get('/rankings')
    rankings.value = data
    loadError.value = ''
  } catch {
    loadError.value = '榜单暂时无法加载'
  }
}

onMounted(loadRankings)
const refreshRankings = debounceRefresh(loadRankings)
useRealtimeRefresh(event => {
  if (isMediaRefreshEvent(event)) refreshRankings()
})
</script>

<style scoped>
.chart-rating { margin-left: auto; }
.note-row-title, .note-row-preview { margin: 0; }
</style>
