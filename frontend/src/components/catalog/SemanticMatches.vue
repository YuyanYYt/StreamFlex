<template>
  <section v-if="items.length" class="content-card semantic-matches" data-testid="semantic-matches">
    <SectionHeader
      title="AI 内容匹配"
      :description="`视频画面与声音中和“${query}”相关的片段。`"
    />
    <div class="rank-list">
      <RouterLink
        v-for="(item, index) in items"
        :key="item.media.id"
        class="rank-list__item semantic-matches__item"
        data-testid="semantic-match"
        :to="{
          name: 'watch',
          params: { id: item.media.id },
          query: item.endSeconds > item.startSeconds ? { t: Math.floor(item.startSeconds) } : {}
        }"
      >
        <span class="rank-list__index">{{ String(index + 1).padStart(2, '0') }}</span>
        <img :src="archivePoster(item.media)" :alt="item.media.title" class="rank-list__poster" loading="lazy" decoding="async">
        <div class="rank-list__body">
          <h3>{{ item.media.title }}</h3>
          <p>
            <template v-if="item.momentTitle">{{ item.momentTitle }} · </template>{{ item.snippet }}
          </p>
        </div>
        <span class="rank-list__score">
          {{ item.endSeconds > item.startSeconds ? formatTimestamp(item.startSeconds) : '全片' }}
        </span>
      </RouterLink>
    </div>
  </section>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
import { RouterLink } from 'vue-router'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { formatTimestamp } from '@/utils/formatters'

defineProps({
  query: {
    type: String,
    default: ''
  },
  items: {
    type: Array,
    default: () => []
  }
})
</script>

<style scoped>
.semantic-matches { margin-bottom: 28px; padding: clamp(16px,2vw,28px); border: 1px solid var(--line-strong); border-left: 3px solid var(--green-deep); border-radius: 4px; background: var(--paper-elevated); box-shadow: none; backdrop-filter: none; }
.semantic-matches .rank-list { gap: 0; }
.semantic-matches__item { display: grid; grid-template-columns: 1.5rem 4rem minmax(0,1fr) auto; align-items: center; gap: 12px; padding: 12px 10px; border-top: 1px solid var(--line); border-radius: 0; background: transparent; color: inherit; transition: background .16s ease; }
.semantic-matches__item:last-child { border-bottom: 1px solid var(--line); }
.semantic-matches__item:hover, .semantic-matches__item:focus-visible { background: var(--paper-card); }
.rank-list__index, .rank-list__score { width: auto; height: auto; color: var(--green-deep); background: none; font: 600 12px var(--font-mono,monospace); font-variant-numeric: tabular-nums; }
.rank-list__poster { width: 100%; height: auto; aspect-ratio: 16/9; object-fit: cover; border-radius: 2px; background: #202225; }
.semantic-matches__item p { display: -webkit-box; overflow: hidden; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; font-size: 12.5px; color: var(--muted); }
@media (max-width: 540px) { .semantic-matches__item { grid-template-columns: 3.2rem minmax(0,1fr) auto; } .rank-list__index { display: none; } }
</style>
