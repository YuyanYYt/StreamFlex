<template>
  <section class="content-card">
    <SectionHeader title="我的收藏" description="收藏会实时同步到内存态后端接口。" />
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
