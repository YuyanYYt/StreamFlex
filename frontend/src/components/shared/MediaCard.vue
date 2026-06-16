<template>
  <article class="media-card" :class="layoutClass">
    <RouterLink :to="`/Flex/watch/${media.id}`" class="media-card__visual">
      <img :src="media.posterUrl" :alt="media.title">
      <span v-if="rank" class="media-card__rank">#{{ rank }}</span>
      <span class="media-card__quality">{{ media.quality }}</span>
      <span v-if="media.vipOnly" class="media-card__vip">VIP</span>
      <span class="media-card__overlay">立即观看</span>
      <span v-if="showProgress" class="media-card__progress">
        <span :style="{ width: `${progressPercent}%` }"></span>
      </span>
    </RouterLink>

    <div class="media-card__body">
      <div class="media-card__topline">
        <span class="media-card__eyebrow">{{ media.year }} · {{ media.region }}</span>
        <span class="media-card__rating">
          <i class="fa-solid fa-star"></i>
          {{ media.rating.toFixed(1) }}
        </span>
      </div>
      <h3 class="media-card__title">{{ media.title }}</h3>
      <p class="media-card__subtitle">{{ media.subtitle || media.genres.join(' / ') }}</p>
      <p v-if="isList" class="media-card__description">{{ media.description }}</p>
    </div>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

const props = defineProps({
  media: {
    type: Object,
    required: true
  },
  layout: {
    type: String,
    default: 'grid'
  },
  rank: {
    type: Number,
    default: null
  },
  progressPercent: {
    type: Number,
    default: 0
  }
})

const isList = computed(() => props.layout === 'list')
const showProgress = computed(() => props.progressPercent > 0)
const layoutClass = computed(() => `media-card--${props.layout}`)
</script>
