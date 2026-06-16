<template>
  <div class="rank-list">
    <RouterLink
      v-for="entry in entries"
      :key="entry.media.id"
      :to="`/Flex/watch/${entry.media.id}`"
      class="rank-list__item"
    >
      <span class="rank-list__index">{{ entry.rank }}</span>
      <img :src="entry.media.posterUrl" :alt="entry.media.title" class="rank-list__poster">
      <div class="rank-list__body">
        <h3>{{ entry.media.title }}</h3>
        <p>{{ entry.media.subtitle || entry.media.genres.join(' / ') }}</p>
      </div>
      <span class="rank-list__score">{{ entry.media.rating.toFixed(1) }}</span>
    </RouterLink>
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
