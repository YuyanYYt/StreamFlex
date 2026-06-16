<template>
  <section class="vip-hero">
    <div class="vip-hero__content">
      <span class="page-hero__badge">{{ response.vipActive ? 'StreamFlex Pro 已生效' : 'StreamFlex Pro' }}</span>
      <h1>{{ response.heroTitle }}</h1>
      <p>{{ response.heroDescription }}</p>

      <div class="tag-row">
        <span v-for="item in response.benefits" :key="item" class="tag-chip tag-chip--vip">{{ item }}</span>
      </div>

      <div class="vip-hero__actions">
        <button class="primary-button primary-button--vip" type="button" :disabled="loading" @click="$emit('action')">
          {{ loading ? '处理中...' : response.ctaLabel }}
        </button>
        <RouterLink v-if="response.vipActive" to="/Flex/profile" class="ghost-button ghost-button--light">
          管理会员
        </RouterLink>
      </div>
    </div>
  </section>
</template>

<script setup>
import { RouterLink } from 'vue-router'

defineProps({
  response: {
    type: Object,
    required: true
  },
  loading: {
    type: Boolean,
    default: false
  }
})

defineEmits(['action'])
</script>
