<template>
  <article class="media-card" :class="layoutClass">
    <RouterLink :to="`/Flex/watch/${media.id}`" class="media-card__visual" :aria-label="`播放《${media.title}》`">
      <img :src="archivePoster(media)" :alt="media.title" loading="lazy" decoding="async">
      <span v-if="rank" class="frame-rank">{{ String(rank).padStart(2, '0') }}</span>
      <span v-if="media.vipOnly" class="frame-vip">PRO</span>
      <span v-if="media.duration" class="frame-duration">{{ media.duration }}</span>
      <span class="frame-play" aria-hidden="true"><i class="fa-solid fa-play"></i></span>
      <span v-if="showProgress" class="media-card__progress">
        <span :style="{ width: `${progressPercent}%` }"></span>
      </span>
    </RouterLink>
    <div class="media-card__body">
      <div class="media-card__topline">
        <span class="media-card__eyebrow">{{ [media.year, media.region, media.quality].filter(Boolean).join(' / ') }}</span>
        <span v-if="media.rating != null" class="media-card__rating" :aria-label="`评分 ${media.rating}`">
          <i aria-hidden="true" class="fa-solid fa-star"></i>{{ Number(media.rating).toFixed(1) }}
        </span>
      </div>
      <h3 class="media-card__title"><RouterLink :to="`/Flex/watch/${media.id}`">{{ media.title }}</RouterLink></h3>
      <p v-if="media.subtitle || media.genres?.length" class="media-card__subtitle">{{ media.subtitle || media.genres.join(' / ') }}</p>
      <p v-if="isList && media.description" class="media-card__description">{{ media.description }}</p>
    </div>
  </article>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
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

<style scoped>
.media-card { min-width: 0; display: flex; flex-direction: column; padding: 0; border: 0; border-radius: 0; background: transparent; color: inherit; box-shadow: none; }
.media-card:hover { transform: none; box-shadow: none; }
.media-card__visual { position: relative; display: block; flex: none; isolation: isolate; aspect-ratio: 16/9; overflow: hidden; border-radius: 3px; background: #242628; }
.media-card__visual img { width: 100%; height: 100%; object-fit: cover; transition: transform .45s cubic-bezier(.22,1,.36,1); }
.media-card__visual:hover img, .media-card__visual:focus-visible img { transform: scale(1.035); }
.frame-vip, .frame-duration, .frame-rank {
  position: absolute; padding: 3px 5px; color: #fff; background: #101113de;
  font: 600 10px/1.2 var(--font-mono, ui-monospace, monospace); letter-spacing: .025em;
}
.frame-vip { top: 7px; right: 7px; }
.frame-duration { bottom: 7px; right: 7px; }
.frame-rank { left: 7px; top: 7px; }
.frame-play {
  position: absolute; inset: 50% auto auto 50%; display: grid; place-items: center; width: 38px; height: 38px;
  border-radius: 50%; background: #f3f1ec; color: #111214; font-size: 12px; transform: translate(-50%, -40%);
  opacity: 0; transition: opacity .2s, transform .2s;
}
.media-card__visual:is(:hover,:focus-visible) .frame-play { opacity: 1; transform: translate(-50%,-50%); }
.media-card__progress { height: 3px; background: #ffffff55; }
.media-card__progress span { background: #22c55e; }
.media-card__body { display: grid; gap: 5px; justify-content: stretch; align-content: start; padding: 12px 0 0; min-width: 0; }
.media-card__eyebrow, .media-card__rating { font: 550 11px/1.45 var(--font-mono, ui-monospace, monospace); }
.media-card__eyebrow, .media-card__subtitle, .media-card__description { color: color-mix(in srgb, currentColor 72%, transparent); }
.media-card__rating { color: inherit; gap: 4px; white-space: nowrap; }
.media-card__rating i { color: currentColor; font-size: 9px; }
.media-card__title { font-size: clamp(1rem,1.55vw,1.35rem); line-height: 1.35; margin: 0; overflow-wrap: anywhere; }
.media-card__title a:is(:hover,:focus-visible) { text-decoration: underline; text-underline-offset: 3px; }
.media-card__subtitle { font-size: 12px; margin: 0; line-height: 1.55; }
.media-card--list { display: grid; grid-template-columns: clamp(120px,25%,270px) minmax(0,1fr); gap: clamp(12px,2.5vw,35px); align-items: center; padding-block: 14px; border-top: 1px solid currentColor; border-color: color-mix(in srgb,currentColor 20%,transparent); }
.media-card--list .media-card__body { padding: 0; }
.media-card__description { font-size: 14px; }
@media (max-width: 560px) {
  .media-card__eyebrow, .media-card__rating { font-size: 10px; }
  .media-card--list { grid-template-columns: minmax(92px,32%) minmax(0,1fr); }
  .media-card--list .media-card__description { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; font-size: 12px; }
}
@media (prefers-reduced-motion: reduce) {
  .media-card__visual img, .frame-play { transition: none; }
}
</style>
