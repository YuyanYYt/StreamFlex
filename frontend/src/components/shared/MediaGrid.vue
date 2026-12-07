<template>
  <div v-if="items.length" class="media-grid" :class="`media-grid--${layout}`">
    <MediaCard
      v-for="media in items"
      :key="media.id"
      :media="media"
      :layout="layout"
      :progress-percent="resolveProgress(media.id)"
    />
  </div>
  <div v-else class="empty-state">
    <h3>{{ emptyTitle }}</h3>
    <p v-if="emptyDescription">{{ emptyDescription }}</p>
  </div>
</template>

<script setup>
import MediaCard from '@/components/shared/MediaCard.vue'

const props = defineProps({
  emptyTitle: { type: String, default: '暂无匹配内容' },
  emptyDescription: { type: String, default: '' },
  items: {
    type: Array,
    default: () => []
  },
  layout: {
    type: String,
    default: 'grid'
  },
  progressMap: {
    type: Object,
    default: () => ({})
  }
})

function resolveProgress(mediaId) {
  return props.progressMap[mediaId] || 0
}
</script>

<style scoped>
.media-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%,248px), 1fr)); gap: clamp(22px,2.8vw,38px) clamp(14px,1.8vw,26px); }
.media-grid--list { grid-template-columns: minmax(0,1fr); gap: 0; }
@media (max-width: 660px) {
  .media-grid--grid { grid-template-columns: repeat(2,minmax(0,1fr)); }
}
@media (max-width: 340px) {
  .media-grid--grid { grid-template-columns: minmax(0,1fr); }
}
</style>
