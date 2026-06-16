<template>
  <section class="content-card">
    <SectionHeader title="我的收藏" description="把想看的内容留在这里，随时继续播放。" />
    <MediaGrid :items="favorites" />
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
