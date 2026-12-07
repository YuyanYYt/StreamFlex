<template>
  <div class="rank-list">
    <RouterLink
      v-for="entry in entries"
      :key="entry.media.id"
      :to="`/Flex/watch/${entry.media.id}`"
      class="rank-list__item"
    >
      <span class="rank-list__index" :class="{ 'rank-list__index--top': entry.rank <= 3 }">{{ String(entry.rank).padStart(2, '0') }}</span>
      <img :src="archivePoster(entry.media)" :alt="entry.media.title" class="rank-list__poster" loading="lazy" decoding="async">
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
import { archivePoster } from '@/components/gallery/posters'
import { RouterLink } from 'vue-router'

defineProps({
  entries: {
    type: Array,
    default: () => []
  }
})
</script>

<style scoped>
.rank-list { display: flex; flex-direction: column; gap: 0; }
.rank-list__item {
  display: grid;
  grid-template-columns: 1.7rem 4rem minmax(0,1fr) auto;
  align-items: center;
  gap: .75rem;
  padding: 12px 10px;
  border-radius: 0;
  border-top: 1px solid var(--line);
  background: transparent;
  color: inherit;
  transition: background .18s ease, padding-left .2s cubic-bezier(.22,1,.36,1);
}
.rank-list__item:last-child { border-bottom: 1px solid var(--line); }
.rank-list__item:hover, .rank-list__item:focus-visible { background: var(--paper-elevated); padding-left: 14px; }
.rank-list__index, .rank-list__score { width: auto; height: auto; justify-content: start; border-radius: 0; background: none; color: inherit; font: 600 12px var(--font-mono,ui-monospace,monospace); font-variant-numeric: tabular-nums; }
.rank-list__index--top { color: var(--green-deep, #16a34a); }
.rank-list__poster { width: 100%; aspect-ratio: 16/9; height: auto; object-fit: cover; border-radius: 2px; background: #202225; }
.rank-list__body h3 { margin: 0; font-family: var(--font-display); font-size: 15px; font-weight: 650; line-height: 1.35; overflow-wrap: anywhere; }
.rank-list__body p, .chart-empty { margin: 2px 0 0; font-size: 12px; color: var(--muted); }
</style>
