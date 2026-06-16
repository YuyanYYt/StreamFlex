<template>
  <div class="media-grid" :class="`media-grid--${layout}`">
    <MediaCard
      v-for="media in items"
      :key="media.id"
      :media="media"
      :layout="layout"
      :progress-percent="resolveProgress(media.id)"
    />
  </div>
  <div v-if="!items.length" class="empty-state">
    <h3>暂时没有匹配内容</h3>
    <p>换个关键词或筛选条件试试看。</p>
  </div>
</template>

<script setup>
import MediaCard from '@/components/shared/MediaCard.vue'

const props = defineProps({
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
