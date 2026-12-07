<template>
  <div ref="root" class="original-home">
    <div id="top"></div>
    <div class="hero-fixed-stage" id="hero-fixed-stage">
      <canvas id="genesis-canvas" aria-label="可长按互动的字符雕塑"></canvas>
      <canvas id="webgl-wave-canvas" aria-hidden="true"></canvas>
      <div class="hero-dim-veil" id="hero-dim-veil"></div>
      <div class="hero-anchor-bl" id="hero-anchor">
        <h1>Film &amp;<br>Reality.</h1>
        <div class="hero-statement-block">
          <p class="hero-comment-line"><span class="hero-cmt-slash">//</span> <strong class="brand-inline">StreamFlex</strong> {{ en ? 'moving image archive' : '动态影像档案' }}</p>
          <p class="hero-building-line">
            <RouterLink to="/Flex/movies">{{ en ? 'Browse films' : '浏览电影片库' }} ↗</RouterLink>
            <template v-if="data?.hero"> · <RouterLink :to="watchLink(data.hero)">{{ en ? 'Now playing' : '本期放映' }}「{{ data.hero.title }}」</RouterLink></template>
          </p>
        </div>
      </div>
      <div class="hero-dock-br" id="hero-caption-br">
        <button type="button" class="hero-colophon-btn" id="hero-colophon-btn" aria-label="切换字符作品"><span class="hero-colophon-title" id="hero-colophon-title">Creation of Adam</span></button>
      </div>
    </div>
    <div id="hero-spacer"></div>
    <div class="body-curtain" id="body-curtain">
      <section id="worlds" class="seam-dark-room">
        <ProjectorDustField variant="dark" :density="62" />
        <div class="ambient-type-wall" aria-hidden="true"></div>
        <div class="sec-wrap">
          <div v-if="data?.hero" class="preface-block" id="js-preface-block" data-scroll-reveal>
            <div class="preface-v1">
              <div class="preface-v1-lead-wrap">
                <span class="pf-monograph-kicker">01</span>
                <p class="preface-v1-lead is-zh"><span class="v1-em">{{ data.hero.title }}。</span><span v-for="(word,i) in preface" :key="i" class="v1-chunk" :class="{ 'is-lit': i <= reveal * preface.length }">{{ word }}</span></p>
              </div>
              <div class="preface-v1-aside is-zh">
                <p class="preface-v1-note is-zh">{{ data.heroBadge }} · {{ data.hero.year }}<br>{{ [data.hero.region, ...(data.hero.genres || []), data.hero.quality, data.hero.duration].filter(Boolean).join(' / ') }}</p>
                <RouterLink :to="watchLink(data.hero)" class="preface-link">{{ en ? 'Play film' : '立即播放' }} ↗</RouterLink>
              </div>
            </div>
          </div>
          <div v-if="popular.length" class="works-block" data-scroll-reveal>
            <div class="sec-head"><h2>Selected Films</h2><RouterLink to="/Flex/sections/popular" class="sec-action-link">{{ en ? 'ALL SELECTIONS' : '全部热门推荐' }} →</RouterLink></div>
            <div class="accordion-strip">
              <RouterLink v-for="(film,i) in popular" :key="film.id" class="shutter-blade" :class="{ active: i === blade }" :to="watchLink(film)" @focus="blade = i" @mouseenter="blade = i">
                <div class="blade-bg" :class="{ 'oasis-fallback': i === 0 }">
                  <img v-if="film.posterUrl && !isDemoPoster(film.posterUrl)" :src="film.posterUrl" :alt="film.title" loading="lazy">
                  <img v-else-if="i === 0" :src="oasisUrl" alt="" class="original-oasis" loading="lazy">
                </div><div class="blade-scrim"></div>
                <div class="blade-top">0{{ i + 1 }} // {{ (film.genres || []).join(' / ') }} · {{ film.year }}</div>
                <div class="blade-bot"><h3>{{ film.title }}</h3><p>{{ film.description }}</p><span class="blade-cta">{{ en ? 'PLAY FILM' : '播放影片' }} ↗</span></div>
              </RouterLink>
            </div>
          </div>
          <p v-else-if="failed || !data" class="program-status" role="status">{{ failed ? '首页片单暂时无法载入。' : '正在载入片单…' }} <button v-if="failed" @click="load">重新加载</button></p>
        </div>
      </section>
      <div class="section-boundary"><canvas class="boundary-canvas" data-from="#16171A" data-to="#F3F1EC"></canvas></div>
      <KineticMarquee
        theme="paper"
        :items="['NEW RELEASES', '4K HDR MASTERING', 'MULTIMODAL STORY AI', 'OPTICAL EXHIBITION', 'MOVING IMAGE ARCHIVE']"
      />
      <section id="notes" class="paper-room">
        <ProjectorDustField variant="paper" :density="38" :beam="false" />
        <div class="sec-wrap">
          <div class="sec-head" data-scroll-reveal><h2>New Releases</h2><RouterLink class="sec-action-link" to="/Flex/sections/latest">{{ en ? 'ALL RELEASES' : '全部新片' }} →</RouterLink></div>
          <div
            class="notes-table"
            data-scroll-reveal
            @pointermove="trackPreviewPointer"
            @pointerleave="previewIdx = -1"
          >
            <RouterLink
              v-for="(film, idx) in latest"
              :key="film.id"
              :to="watchLink(film)"
              class="note-row"
              data-cursor="play"
              @pointerenter="previewIdx = idx"
            >
              <span class="note-date">{{ film.year }}</span><span class="note-cat">{{ (film.genres || []).join(' / ') }}</span>
              <span class="note-title-wrap"><span class="note-cursor">█</span><span>{{ film.title }}</span></span>
              <span class="note-read">{{ film.duration || film.quality }} →</span>
            </RouterLink>
          </div>
          <HoverPreviewPlate :items="latest" :active-index="previewIdx" :pointer-x="previewPos.x" :pointer-y="previewPos.y" />
          <SeriesExhibit v-if="series.length" :key="exhibitKey" :films="series" />
        </div>
      </section>
      <div class="section-boundary"><canvas class="boundary-canvas" data-from="#F3F1EC" data-to="#16171A"></canvas></div>
    </div>
  </div>
</template>
<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import http from '@/api/http'
import oasisUrl from '@/assets/gallery/oasis.jpg'
import { isDemoPoster } from '@/components/gallery/posters'
import SeriesExhibit from '@/components/gallery/SeriesExhibit.vue'
import HoverPreviewPlate from '@/components/motion/HoverPreviewPlate.vue'
import KineticMarquee from '@/components/motion/KineticMarquee.vue'
import ProjectorDustField from '@/components/motion/ProjectorDustField.vue'
import { mountOriginalHero } from '@/components/gallery/originalHero'
import { mountTypeWall } from '@/components/gallery/originalWall'
import { language } from '@/components/gallery/language'
import { debounceRefresh, isMediaRefreshEvent, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'
import { useScrollReveal } from '@/composables/useScrollReveal'
import '@/components/gallery/home.css'
const root = ref(null), data = ref(null), failed = ref(false), blade = ref(0), reveal = ref(0)
useScrollReveal(root, () => data.value?.hero?.id)
const previewIdx = ref(-1)
const previewPos = ref({ x: 0, y: 0 })
function trackPreviewPointer(event) {
  previewPos.value = { x: event.clientX, y: event.clientY }
}
const en = computed(() => language.value === 'en')
const section = id => computed(() => data.value?.sections?.find(s => s.id === id)?.items || [])
const popular = section('popular'), latest = section('latest'), series = section('series')
const exhibitKey = computed(() => JSON.stringify(series.value.map(f => [f.id,f.title,f.posterUrl,f.genres,f.description,f.quality,f.year])))
const preface = computed(() => (data.value?.hero?.description || '').match(/[^，。！？；]+[，。！？；]?/g) || [])
const watchLink = film => ({ name: 'watch', params: { id: film.id } })
let disposeHero, disposeWall, generation = 0
function updatePreface() {
  const block = root.value?.querySelector('.preface-v1-lead')
  if (block) reveal.value = Math.max(0, Math.min(1, (innerHeight * .9 - block.getBoundingClientRect().top) / (innerHeight * .42)))
}
async function load() {
  const version = ++generation
  failed.value = false
  try {
    const result = await http.get('/home')
    if (version === generation) data.value = result.data
  } catch { if (version === generation) failed.value = true }
}
onMounted(() => {
  disposeHero = mountOriginalHero(root.value)
  disposeWall = mountTypeWall(root.value)
  window.addEventListener('scroll', updatePreface, { passive: true })
  load()
})
onBeforeUnmount(() => {
  generation++
  disposeHero?.(); disposeWall?.()
  window.removeEventListener('scroll', updatePreface)
})
const refresh = debounceRefresh(() => { if (root.value) load() })
useRealtimeRefresh(event => { if (isMediaRefreshEvent(event)) refresh() })
</script>
<style scoped>
.original-home { background: var(--dark-room); }
.original-home :where(h1,h2,h3,p) { margin: 0; }
.hero-anchor-bl h1 { margin-bottom: 18px; }
@media(min-width: 761px) { .original-home .hero-dock-br { right: max(106px, 7vw); } }
.hero-building-line a { pointer-events: auto; text-decoration: underline; text-decoration-color: #b4b2a8; text-underline-offset: 3px; }
.hero-building-line a:hover { color: var(--green-deep); }
.static-art { background: var(--paper) url('@/assets/gallery/creation-hands.jpg') center/cover; position: absolute; }
.shutter-blade:nth-child(4n + 2) .blade-bg { background: radial-gradient(circle at 65% 35%, #204f35, #1a1c20 58%, #111214); }
.shutter-blade:nth-child(4n + 3) .blade-bg { background: linear-gradient(135deg, #34383d, #15171a 66%, #1d3728); }
.shutter-blade:nth-child(4n) .blade-bg { background: radial-gradient(circle at 30% 70%, #52524c, #18191d 65%, #111214); }
.original-home .blade-bg .original-oasis { object-position: 50% 15%; transform: scale(1.2); }
.program-status { color: var(--paper); }
@media (prefers-reduced-motion: reduce) {
  .original-home .v1-chunk { color: #c4c4c0; }
}
</style>
