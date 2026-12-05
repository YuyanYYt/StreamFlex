<template>
  <section class="content-card">
    <SectionHeader title="我的收藏" />
    <MediaGrid :items="favorites" empty-title="还没有收藏影片" empty-description="在播放页收藏影片后，可以在这里找到它。" />
  </section>
</template>

<script setup>
import MediaGrid from '@/components/shared/MediaGrid.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'

defineProps({
  favorites: {
    type: Array,
    default: () => []
  }
})
</script>
