<template>
  <section class="page-hero">
    <div class="page-hero__content">
      <span v-if="badge" class="page-hero__badge">{{ badge }}</span>
      <h1 class="page-hero__title">{{ title }}</h1>
      <p class="page-hero__description">{{ description }}</p>
      <div v-if="$slots.actions" class="page-hero__actions">
        <slot name="actions" />
      </div>
    </div>
    <div v-if="media" class="page-hero__poster">
      <img :src="media.posterUrl" :alt="media.title">
    </div>
  </section>
</template>

<script setup>
defineProps({
  badge: {
    type: String,
    default: ''
  },
  title: {
    type: String,
    required: true
  },
  description: {
    type: String,
    required: true
  },
  media: {
    type: Object,
    default: null
  }
})
</script>
