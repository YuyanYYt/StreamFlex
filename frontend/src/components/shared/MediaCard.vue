<template>
  <article class="media-card" :class="layoutClass">
    <RouterLink
      ref="visualRef"
      :to="`/Flex/watch/${media.id}`"
      class="media-card__visual"
      :aria-label="`播放《${media.title}》`"
      data-cursor="play"
      @pointermove="handleCardPointer"
      @pointerleave="resetCardPointer"
    >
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
import { computed, ref } from 'vue'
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
const visualRef = ref(null)

function handleCardPointer(event) {
  if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const el = visualRef.value?.$el || visualRef.value
  if (!el?.getBoundingClientRect) return
  const rect = el.getBoundingClientRect()
  const px = (event.clientX - rect.left) / Math.max(1, rect.width)
  const py = (event.clientY - rect.top) / Math.max(1, rect.height)
  el.style.setProperty('--mx', `${(px * 100).toFixed(1)}%`)
  el.style.setProperty('--my', `${(py * 100).toFixed(1)}%`)
  el.style.setProperty('--rx', `${((0.5 - py) * 6.5).toFixed(2)}deg`)
  el.style.setProperty('--ry', `${((px - 0.5) * 7.5).toFixed(2)}deg`)
  el.style.setProperty('--glare', '1')
}

function resetCardPointer() {
  const el = visualRef.value?.$el || visualRef.value
  if (!el?.style) return
  el.style.setProperty('--rx', '0deg')
  el.style.setProperty('--ry', '0deg')
  el.style.setProperty('--glare', '0')
}
</script>

<style scoped>
.media-card { min-width: 0; display: flex; flex-direction: column; padding: 0; border: 0; border-radius: 0; background: transparent; color: inherit; box-shadow: none; }
.media-card:hover { transform: none; box-shadow: none; }
.media-card__visual {
  position: relative;
  display: block;
  flex: none;
  isolation: isolate;
  aspect-ratio: 16/9;
  overflow: hidden;
  border-radius: 8px;
  border: 1px solid color-mix(in srgb, currentColor 13%, transparent);
  background: #202225;
  transform: perspective(920px) rotateX(var(--rx, 0deg)) rotateY(var(--ry, 0deg));
  transition: transform 0.36s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.36s ease, border-color 0.24s ease;
  will-change: transform;
}
.media-card__visual::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: 2;
  pointer-events: none;
  border-radius: inherit;
  padding: 1px;
  opacity: var(--glare, 0);
  background: radial-gradient(190px circle at var(--mx, 50%) var(--my, 50%), rgba(34, 197, 94, 0.65), rgba(255, 255, 255, 0.25) 45%, transparent 75%);
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  -webkit-mask-composite: xor;
  mask-composite: exclude;
  transition: opacity 0.26s ease;
}
.media-card__visual::after {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: var(--glare, 0);
  background: radial-gradient(260px circle at var(--mx, 50%) var(--my, 50%), rgba(255, 255, 255, 0.2), transparent 68%);
  transition: opacity 0.25s ease;
}
.media-card__visual:hover {
  border-color: rgba(34, 197, 94, 0.38);
  box-shadow: 0 22px 44px rgba(11, 12, 14, 0.22);
}
.media-card__visual img { width: 100%; height: 100%; object-fit: cover; transition: transform .5s cubic-bezier(.22,1,.36,1); }
.media-card__visual:hover img, .media-card__visual:focus-visible img { transform: scale(1.04); }
.frame-vip, .frame-duration, .frame-rank {
  position: absolute;
  padding: 3px 6px;
  border-radius: 2px;
  color: #f4f2ee;
  background: rgba(14, 15, 18, 0.86);
  backdrop-filter: blur(6px);
  font: 600 10px/1.2 var(--font-mono, ui-monospace, monospace);
  letter-spacing: .04em;
}
.frame-vip {
  top: 8px;
  right: 8px;
  color: #111214;
  background: #f3f1ec;
  border: 1px solid rgba(17, 18, 20, 0.2);
}
.frame-duration { bottom: 9px; right: 8px; font-variant-numeric: tabular-nums; }
.frame-rank { left: 8px; top: 8px; border: 1px solid rgba(255, 255, 255, 0.16); }
.frame-play {
  position: absolute;
  inset: 50% auto auto 50%;
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.25);
  background: rgba(243, 241, 236, 0.94);
  color: #111214;
  font-size: 12px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.36);
  transform: translate(-50%, -40%);
  opacity: 0;
  transition: opacity .22s ease, transform .22s cubic-bezier(.22,1,.36,1);
}
.media-card__visual:is(:hover,:focus-visible) .frame-play { opacity: 1; transform: translate(-50%,-50%); }
.media-card__progress { position: absolute; left: 0; right: 0; bottom: 0; height: 3px; background: rgba(255, 255, 255, 0.28); }
.media-card__progress span { display: block; height: 100%; background: #22c55e; }
.media-card__body { display: grid; gap: 5px; justify-content: stretch; align-content: start; padding: 12px 0 0; min-width: 0; }
.media-card__eyebrow, .media-card__rating { font: 550 11px/1.45 var(--font-mono, ui-monospace, monospace); font-variant-numeric: tabular-nums; }
.media-card__eyebrow, .media-card__subtitle, .media-card__description { color: color-mix(in srgb, currentColor 66%, transparent); }
.media-card__rating { color: inherit; gap: 4px; white-space: nowrap; }
.media-card__rating i { color: var(--green-deep, #16a34a); font-size: 9.5px; }
.media-card__title {
  font-family: var(--font-display);
  font-size: clamp(1rem,1.45vw,1.25rem);
  font-weight: 650;
  letter-spacing: -0.022em;
  line-height: 1.32;
  margin: 0;
  overflow-wrap: anywhere;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
}
.media-card__title a { transition: color .16s ease; }
.media-card__title a:is(:hover,:focus-visible) { color: var(--green-deep, #16a34a); text-decoration: underline; text-underline-offset: 3px; }
.media-card__subtitle {
  font-size: 12.5px;
  margin: 0;
  line-height: 1.55;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 1;
  overflow: hidden;
}
.media-card--list {
  display: grid;
  grid-template-columns: clamp(132px,25%,270px) minmax(0,1fr);
  gap: clamp(12px,2.5vw,35px);
  align-items: center;
  padding-block: 16px;
  border-top: 1px solid currentColor;
  border-color: color-mix(in srgb,currentColor 16%,transparent);
}
.media-card--list:last-child {
  border-bottom: 1px solid color-mix(in srgb,currentColor 16%,transparent);
}
.media-card--list .media-card__body { padding: 0; }
.media-card__description { font-size: 13.8px; line-height: 1.65; }
@media (max-width: 560px) {
  .media-card__eyebrow, .media-card__rating { font-size: 10px; }
  .media-card--list { grid-template-columns: minmax(118px,36%) minmax(0,1fr); }
  .media-card--list .frame-duration { display: none; }
  .media-card--list .media-card__description { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; font-size: 12px; }
}
@media (prefers-reduced-motion: reduce) {
  .media-card__visual img, .frame-play { transition: none; }
}
</style>
