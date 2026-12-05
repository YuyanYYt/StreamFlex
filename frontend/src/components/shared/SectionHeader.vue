<template>
  <div class="section-header">
    <div>
      <h2 class="section-header__title">{{ title }}</h2>
      <p v-if="description" class="section-header__description">{{ description }}</p>
    </div>
    <RouterLink
      v-if="actionLabel && actionTo"
      :to="actionTo"
      class="section-header__action"
    >
      {{ actionLabel }} <span aria-hidden="true">↗</span>
    </RouterLink>
    <div v-else-if="$slots.action" class="section-header__action-slot">
      <slot name="action" />
    </div>
  </div>
</template>

<script setup>
import { RouterLink } from 'vue-router'

defineProps({
  title: {
    type: String,
    required: true
  },
  description: {
    type: String,
    default: ''
  },
  actionLabel: {
    type: String,
    default: ''
  },
  actionTo: {
    type: [String, Object],
    default: null
  }
})
</script>
