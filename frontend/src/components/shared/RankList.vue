<template>
  <div class="rank-list">
    <RouterLink
      v-for="entry in entries"
      :key="entry.media.id"
      :to="`/Flex/watch/${entry.media.id}`"
      class="rank-list__item"
    >
      <span class="rank-list__index">{{ String(entry.rank).padStart(2, '0') }}</span>
      <img :src="entry.media.posterUrl" :alt="entry.media.title" class="rank-list__poster">
      <div class="rank-list__body">
        <h3>{{ entry.media.title }}</h3>
        <p>{{ entry.media.subtitle || entry.media.genres?.join(' / ') }}</p>
      </div>
      <span v-if="entry.media.rating != null" class="rank-list__score" :aria-label="`评分 ${entry.media.rating}`">{{ Number(entry.media.rating).toFixed(1) }}</span>
    </RouterLink>
    <p v-if="!entries.length" class="chart-empty">本榜暂无影片</p>
  </div>
</template>

<script setup>
import { RouterLink } from 'vue-router'

defineProps({
  entries: {
    type: Array,
    default: () => []
  }
})
</script>

<style scoped>
.rank-list { gap: 0; }
.rank-list__item { grid-template-columns: 1.6rem 3.5rem minmax(0,1fr) auto; gap: .65rem; padding: 12px 2px; border-radius: 0; border-top: 1px solid #c7c6bf; background: transparent; color: inherit; }
.rank-list__item:hover, .rank-list__item:focus-visible { background: #faf9f6; }
.rank-list__index, .rank-list__score { width: auto; height: auto; justify-content: start; border-radius: 0; background: none; color: inherit; font: 550 12px var(--font-mono,ui-monospace,monospace); }
.rank-list__item:first-child .rank-list__index { color: #126b38; }
.rank-list__poster { width: 100%; height: 38px; border-radius: 2px; }
.rank-list__body h3 { font-size: 15px; line-height: 1.4; overflow-wrap: anywhere; }
.rank-list__body p, .chart-empty { font-size: 12px; color: #67655f; }
</style>
