<template>
  <div class="scroll-progress-rail" aria-hidden="true">
    <span class="scroll-progress-bar" :style="{ transform: `scaleX(${progress})` }"></span>
  </div>

  <div v-if="grainActive" class="cinema-grain-veil" aria-hidden="true"></div>

  <Transition name="dock-reveal">
    <aside v-if="dockVisible" class="cinema-quick-dock" aria-label="页面进度与胶片质感控制">
      <span class="dock-scene">
        <i aria-hidden="true"></i>{{ sceneCode }}
      </span>
      <span class="dock-pct">{{ formattedPercent }}</span>
      <button
        type="button"
        class="dock-btn"
        :aria-pressed="grainActive"
        title="切换 35mm 胶片颗粒质感"
        @click="toggleGrain"
      >
        GRAIN
      </button>
      <button
        type="button"
        class="dock-btn dock-btn--top"
        aria-label="回到顶部"
        title="回到顶部"
        @click="scrollToTop"
      >
        ↑
      </button>
    </aside>
  </Transition>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

const GRAIN_STORAGE_KEY = 'streamflex-film-grain'
const route = useRoute()
const progress = ref(0)
const scrollY = ref(0)
const grainActive = ref(readGrain())

const SCENE_MAP = {
  home: 'GALLERY',
  movies: 'FILMS',
  series: 'SERIES',
  search: 'SEARCH',
  'section-feed': 'CURATED',
  guide: 'GUIDE',
  'optical-lab': 'LAB',
  hotlist: 'CHARTS',
  vip: 'PRO',
  watch: 'SCREENING',
  profile: 'DOSSIER',
  history: 'JOURNAL'
}

const sceneCode = computed(() => SCENE_MAP[route.name] || 'ARCHIVE')
const formattedPercent = computed(() => `${String(Math.round(progress.value * 100)).padStart(3, '0')}%`)
const dockVisible = computed(() => scrollY.value > 180)

let ticking = false
function updateScroll() {
  ticking = false
  const top = window.scrollY || document.documentElement.scrollTop || 0
  scrollY.value = top
  const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight)
  progress.value = Math.max(0, Math.min(1, top / max))
}

function onScroll() {
  if (!ticking) {
    ticking = true
    requestAnimationFrame(updateScroll)
  }
}

function toggleGrain() {
  grainActive.value = !grainActive.value
  try {
    localStorage.setItem(GRAIN_STORAGE_KEY, grainActive.value ? '1' : '0')
  } catch {
    // Visual preference works without storage.
  }
}

function readGrain() {
  try {
    const saved = localStorage.getItem(GRAIN_STORAGE_KEY)
    return saved === null ? true : saved === '1'
  } catch {
    return true
  }
}

function scrollToTop() {
  const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'
  window.scrollTo({ top: 0, behavior })
}

onMounted(() => {
  updateScroll()
  window.addEventListener('scroll', onScroll, { passive: true })
  window.addEventListener('resize', onScroll, { passive: true })
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', onScroll)
  window.removeEventListener('resize', onScroll)
})
</script>

<style scoped>
.scroll-progress-rail {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  height: 2px;
  z-index: 520;
  pointer-events: none;
  background: transparent;
}

.scroll-progress-bar {
  display: block;
  width: 100%;
  height: 100%;
  transform-origin: 0 50%;
  background: linear-gradient(90deg, #16a34a, #22c55e, #86efac);
  box-shadow: 0 0 10px rgba(34, 197, 94, 0.65);
  will-change: transform;
}

.cinema-grain-veil {
  position: fixed;
  inset: 0;
  z-index: 480;
  pointer-events: none;
  opacity: 0.032;
  mix-blend-mode: overlay;
  background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 180 180' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
  background-size: 180px 180px;
}

.cinema-quick-dock {
  position: fixed;
  left: 20px;
  bottom: 24px;
  z-index: 290;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 34px;
  padding: 0 6px 0 12px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 999px;
  background: rgba(18, 19, 22, 0.88);
  backdrop-filter: blur(12px);
  color: #f4f2ee;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.05em;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.28);
  transition: opacity 0.3s ease, border-color 0.2s ease;
}

.cinema-quick-dock:hover {
  border-color: rgba(34, 197, 94, 0.42);
}

:global(body.is-cinema-lights-off) .cinema-quick-dock {
  opacity: 0.22;
}

:global(body.is-cinema-lights-off) .cinema-quick-dock:hover {
  opacity: 1;
}

.dock-scene {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: rgba(244, 242, 238, 0.72);
}

.dock-scene i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--green);
  box-shadow: 0 0 6px rgba(34, 197, 94, 0.8);
}

.dock-pct {
  padding-right: 4px;
  color: #ffffff;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.dock-btn {
  height: 22px;
  padding: 0 8px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.05);
  color: rgba(244, 242, 238, 0.68);
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.05em;
  cursor: pointer;
  transition: background 0.16s ease, color 0.16s ease, border-color 0.16s ease;
}

.dock-btn:hover {
  color: #ffffff;
  border-color: rgba(255, 255, 255, 0.32);
}

.dock-btn[aria-pressed="true"] {
  color: #4ade80;
  border-color: rgba(34, 197, 94, 0.42);
  background: rgba(34, 197, 94, 0.12);
}

.dock-btn--top {
  width: 22px;
  padding: 0;
  display: inline-grid;
  place-items: center;
}

.dock-reveal-enter-active,
.dock-reveal-leave-active {
  transition: opacity 0.24s ease, transform 0.24s cubic-bezier(0.22, 1, 0.36, 1);
}

.dock-reveal-enter-from,
.dock-reveal-leave-to {
  opacity: 0;
  transform: translateY(10px);
}

@media (max-width: 720px) {
  .cinema-quick-dock {
    display: none;
  }
}
</style>
