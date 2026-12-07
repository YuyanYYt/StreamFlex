<template>
  <NotesDirectory label="全站热榜 / Charts" title="Screening Charts." description="综合站内真实完播、播放热度与评分实时更新的放映排行。">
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
    <div
      v-if="rankings"
      class="notes-list charts-list"
      @pointermove="trackPointer"
      @pointerleave="hoveredIdx = -1"
    >
      <RouterLink v-for="(entry, idx) in rankings[active]" :key="entry.media.id"
        class="note-row chart-row"
        :class="`chart-row--rank-${entry.rank}`"
        :to="{ name: 'watch', params: { id: entry.media.id } }"
        @pointerenter="hoveredIdx = idx">
        <span class="chart-rank" :class="{ 'chart-rank--top': entry.rank <= 3 }">{{ String(entry.rank).padStart(2, '0') }}</span>
        <div class="chart-poster">
          <img :src="archivePoster(entry.media)" :alt="entry.media.title" loading="lazy" decoding="async">
          <span v-if="entry.media.vipOnly" class="chart-pro">PRO</span>
        </div>
        <div class="chart-copy">
          <div class="note-row-meta">
            <span class="note-row-topic">{{ entry.media.type === 'series' ? 'SERIES' : 'FILM' }}</span>
            <span>·</span><span>{{ entry.media.year }}</span>
            <span v-if="entry.media.region">· {{ entry.media.region }}</span>
            <span v-if="entry.media.genres?.length">/ {{ entry.media.genres.join(' · ') }}</span>
            <span v-if="entry.media.rating != null" class="chart-rating">★ {{ Number(entry.media.rating).toFixed(1) }}</span>
          </div>
          <div class="note-row-head">
            <h2 class="note-row-title">{{ entry.media.title }}</h2>
            <span class="note-row-cursor" aria-hidden="true">↗</span>
          </div>
          <p class="note-row-preview">{{ entry.media.description || entry.media.subtitle }}</p>
        </div>
      </RouterLink>
      <div v-if="!rankings[active].length" class="empty-state">
        <h3>本榜暂无影片</h3>
      </div>
      <HoverPreviewPlate
        v-if="rankings[active].length"
        :items="rankings[active].map(e => e.media)"
        :active-index="hoveredIdx"
        :pointer-x="pointer.x"
        :pointer-y="pointer.y"
      />
    </div>
    <div v-else-if="loadError" class="empty-state" role="alert">
      <h3>{{ loadError }}</h3>
      <div class="chart-retry"><button class="primary-button" type="button" @click="loadRankings">重新加载</button></div>
    </div>
    <div v-else class="page-status">正在更新榜单…</div>
  </NotesDirectory>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import http from '@/api/http'
import HoverPreviewPlate from '@/components/motion/HoverPreviewPlate.vue'
import NotesDirectory from '@/components/profile/NotesDirectory.vue'
import { debounceRefresh, isMediaRefreshEvent, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'

const boards = [
  { id: 'overall', label: '全站总榜' },
  { id: 'movies', label: '电影热榜' },
  { id: 'series', label: '剧集热榜' }
]
const rankings = ref(null)
const loadError = ref('')
const hoveredIdx = ref(-1)
const pointer = ref({ x: 0, y: 0 })
function trackPointer(event) {
  pointer.value = { x: event.clientX, y: event.clientY }
}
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
.chart-row {
  display: grid;
  grid-template-columns: 3rem clamp(120px, 18vw, 188px) minmax(0, 1fr);
  align-items: center;
  gap: clamp(16px, 2.4vw, 30px);
  padding-block: 18px;
  transition: opacity 0.25s ease, transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), background 0.25s ease;
}
.charts-list:hover .chart-row:not(:hover) {
  opacity: 0.56;
}
.chart-row:hover {
  transform: translateX(6px);
}
.chart-rank {
  font-family: var(--font-display);
  font-size: clamp(1.45rem, 2.35vw, 2.15rem);
  font-weight: 700;
  letter-spacing: -0.045em;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.chart-rank--top {
  color: var(--green-deep);
}
.chart-row--rank-1 .chart-rank { color: #9c7834; }
.chart-row--rank-2 .chart-rank { color: #68707a; }
.chart-row--rank-3 .chart-rank { color: #8f5d3e; }
.chart-poster {
  position: relative;
  aspect-ratio: 16 / 9;
  overflow: hidden;
  border-radius: 4px;
  border: 1px solid var(--line);
  background: #202225;
}
.chart-poster img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.45s cubic-bezier(0.22, 1, 0.36, 1);
}
.chart-row:hover .chart-poster img {
  transform: scale(1.04);
}
.chart-pro {
  position: absolute;
  top: 6px;
  right: 6px;
  padding: 2px 5px;
  border-radius: 2px;
  background: #f3f1ec;
  color: #111214;
  font: 600 9.5px/1.2 var(--font-mono);
}
.chart-copy {
  min-width: 0;
}
.chart-rating {
  margin-left: auto;
  color: var(--ink);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.note-row-title, .note-row-preview { margin: 0; }
.chart-retry { margin-top: 14px; }
@media (max-width: 640px) {
  .chart-row { grid-template-columns: 2rem 104px minmax(0, 1fr); gap: 12px; }
  .chart-copy .note-row-preview { display: none; }
}
</style>
