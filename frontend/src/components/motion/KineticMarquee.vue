<template>
  <div
    ref="rootRef"
    class="kinetic-marquee"
    :class="`kinetic-marquee--${theme}`"
    aria-hidden="true"
  >
    <div ref="trackRef" class="kinetic-marquee__track">
      <div v-for="copy in 2" :key="copy" class="kinetic-marquee__group">
        <template v-for="(item, idx) in items" :key="`${copy}-${idx}`">
          <span class="kinetic-marquee__item">{{ item }}</span>
          <span class="kinetic-marquee__sep">✦</span>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps({
  items: {
    type: Array,
    default: () => [
      'MOVING IMAGE ARCHIVE',
      '4K HDR SCREENING ROOM',
      'MULTIMODAL STORY AI',
      'OPTICAL LAB EXPERIMENTS',
      'CURATED CINEMA & SERIES'
    ]
  },
  theme: {
    type: String,
    default: 'dark'
  },
  speed: {
    type: Number,
    default: 0.55
  }
})

const rootRef = ref(null)
const trackRef = ref(null)
let offset = 0
let velocityBoost = 0
let direction = -1
let lastScrollY = 0
let inView = false
let rafId = 0
let observer, reducedMedia

function tick() {
  if (!inView || reducedMedia?.matches) {
    rafId = 0
    return
  }
  const track = trackRef.value
  const groupWidth = track?.firstElementChild?.offsetWidth || 0
  if (groupWidth > 0) {
    velocityBoost *= 0.92
    const delta = (props.speed + velocityBoost) * direction
    offset += delta
    if (offset <= -groupWidth) offset += groupWidth
    if (offset > 0) offset -= groupWidth
    track.style.transform = `translate3d(${offset.toFixed(2)}px, 0, 0)`
  }
  rafId = requestAnimationFrame(tick)
}

function wake() {
  if (!rafId && inView && !reducedMedia?.matches) {
    rafId = requestAnimationFrame(tick)
  }
}

function handleScroll() {
  const y = window.scrollY || 0
  const dy = y - lastScrollY
  lastScrollY = y
  if (Math.abs(dy) > 0.5) {
    direction = dy >= 0 ? -1 : 1
    velocityBoost = Math.min(5.5, velocityBoost + Math.abs(dy) * 0.065)
    wake()
  }
}

onMounted(() => {
  lastScrollY = window.scrollY || 0
  reducedMedia = window.matchMedia('(prefers-reduced-motion: reduce)')
  observer = new IntersectionObserver(([entry]) => {
    inView = Boolean(entry?.isIntersecting)
    if (inView) wake()
  }, { rootMargin: '120px' })
  if (rootRef.value) observer.observe(rootRef.value)
  window.addEventListener('scroll', handleScroll, { passive: true })
})

onBeforeUnmount(() => {
  cancelAnimationFrame(rafId)
  observer?.disconnect()
  window.removeEventListener('scroll', handleScroll)
})
</script>

<style scoped>
.kinetic-marquee {
  position: relative;
  overflow: hidden;
  padding: 15px 0;
  border-top: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
  user-select: none;
}

.kinetic-marquee--dark {
  background: #111215;
  border-color: var(--line-dark);
  color: rgba(244, 242, 238, 0.86);
}

.kinetic-marquee--paper {
  background: var(--paper-elevated);
  border-color: var(--line);
  color: var(--ink);
}

.kinetic-marquee__track {
  display: flex;
  width: max-content;
  will-change: transform;
}

.kinetic-marquee__group {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.kinetic-marquee__item {
  padding-inline: clamp(16px, 2.2vw, 30px);
  font-family: var(--font-display);
  font-size: clamp(13px, 1.35vw, 17px);
  font-weight: 650;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  white-space: nowrap;
}

.kinetic-marquee__sep {
  color: var(--green);
  font-size: 11px;
}
</style>
