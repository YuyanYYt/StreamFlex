<template>
  <div class="film-deck" data-scroll-reveal>
    <div class="film-deck__head">
      <div>
        <div class="article-meta">
          <span class="tag-accent">INTERACTIVE DOSSIER</span>
          <span v-if="detail.media.badge">{{ detail.media.badge }}</span>
          <span v-if="detail.media.releaseDate">RELEASE · {{ detail.media.releaseDate }}</span>
        </div>
        <h2 class="article-title">影片档案与幕次台</h2>
      </div>

      <div class="film-deck__tabs" role="tablist" aria-label="影片档案视图">
        <span
          class="film-deck__pill"
          :style="{ transform: `translate3d(${activeTabIndex * 100}%, 0, 0)` }"
          aria-hidden="true"
        ></span>
        <button
          v-for="(tab, idx) in tabs"
          :key="tab.id"
          type="button"
          role="tab"
          class="film-deck__tab"
          :class="{ 'is-active': activeTab === tab.id }"
          :aria-selected="activeTab === tab.id"
          @click="activeTab = tab.id"
        >
          <small>0{{ idx + 1 }}</small>
          <span>{{ tab.label }}</span>
        </button>
      </div>
    </div>

    <Transition name="deck-panel" mode="out-in">
      <div v-if="activeTab === 'dossier'" key="dossier" role="tabpanel" class="film-deck__panel">
        <p class="article-deck">{{ detail.media.description || detail.media.subtitle || '暂无剧情简介。' }}</p>

        <div v-if="detail.media.tags?.length" class="film-deck__tags" aria-label="影片标签">
          <RouterLink
            v-for="tag in detail.media.tags"
            :key="tag"
            :to="{ name: 'search', query: { keyword: tag } }"
            class="film-deck__tag"
          >
            <span>#</span>{{ tag }} <i>↗</i>
          </RouterLink>
        </div>

        <div class="film-bento-grid">
          <article class="bento-tile" @pointermove="moveSpotlight" @pointerleave="clearSpotlight">
            <span class="bento-label">01 // CHANNEL · 频道</span>
            <strong>{{ detail.creatorName || 'StreamFlex Studio' }}</strong>
            <small>{{ detail.creatorFollowers || '官方策展频道' }}</small>
          </article>

          <article class="bento-tile" @pointermove="moveSpotlight" @pointerleave="clearSpotlight">
            <span class="bento-label">02 // FORMAT · 放映规格</span>
            <strong>{{ detail.media.quality || 'HD' }}</strong>
            <small>{{ [detail.media.region, detail.media.duration].filter(Boolean).join(' · ') || '标准院线画幅' }}</small>
          </article>

          <article class="bento-tile" @pointermove="moveSpotlight" @pointerleave="clearSpotlight">
            <span class="bento-label">03 // RATING · 口碑指数</span>
            <strong>{{ animatedRating }} <span class="bento-unit">/ 10</span></strong>
            <div class="bento-meter" aria-hidden="true">
              <span :style="{ width: `${Math.min(100, (Number(detail.media.rating) || 0) * 10)}%` }"></span>
            </div>
          </article>

          <article class="bento-tile" @pointermove="moveSpotlight" @pointerleave="clearSpotlight">
            <span class="bento-label">04 // AUDIENCE · 观影热度</span>
            <strong>{{ formatCount(animatedViews) }}</strong>
            <small>{{ formatCount(detail.commentsCount) }} 条讨论 · {{ detail.likeCount || 0 }} 次点赞</small>
          </article>
        </div>
      </div>

      <div v-else-if="activeTab === 'scenes'" key="scenes" role="tabpanel" class="film-deck__panel">
        <p class="film-deck__hint">
          <span>{{ outline?.chapters?.length ? 'AI 已提取剧情章节节点，点击卡片即可精准跳转对应画面。' : '按影片时轴切分的幕次快跳卡片，点击即可定位播放进度。' }}</span>
          <strong v-if="!locked">当前进度 {{ formatTimestamp(currentTime) }}</strong>
        </p>

        <div class="scene-reel-grid">
          <button
            v-for="(scene, idx) in sceneCards"
            :key="`${scene.seconds}-${idx}`"
            type="button"
            class="scene-card"
            :class="{ 'is-current': idx === currentSceneIndex }"
            :disabled="locked || !canSeek"
            data-cursor="seek"
            @pointermove="moveSpotlight"
            @pointerleave="clearSpotlight"
            @click="$emit('seek', scene.seconds)"
          >
            <div class="scene-card__top">
              <span class="scene-card__idx">SCENE {{ String(idx + 1).padStart(2, '0') }}</span>
              <time class="scene-card__time">{{ formatTimestamp(scene.seconds) }}</time>
            </div>
            <strong>{{ scene.title }}</strong>
            <p>{{ scene.summary }}</p>
            <span class="scene-card__cta">定位播放 ↗</span>
          </button>
        </div>
      </div>

      <div v-else key="poster" role="tabpanel" class="film-deck__panel">
        <p class="film-deck__hint">
          <span>移动光标扫描胶片蓝图与原画图层，按住左键或空格键可展开全幅海报。</span>
          <strong>LASER SLICER // INTERACTIVE</strong>
        </p>
        <PosterSlicer :media="detail.media" />
      </div>
    </Transition>
  </div>
</template>

<script setup>
import { animate } from 'animejs'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import PosterSlicer from './PosterSlicer.vue'
import { formatCount, formatTimestamp } from '@/utils/formatters'

const props = defineProps({
  detail: { type: Object, required: true },
  outline: { type: Object, default: null },
  currentTime: { type: Number, default: 0 },
  videoDuration: { type: Number, default: 0 },
  locked: Boolean,
  canSeek: Boolean
})

defineEmits(['seek'])

const tabs = [
  { id: 'dossier', label: '档案概览' },
  { id: 'scenes', label: '幕次快跳' },
  { id: 'poster', label: '胶片解构' }
]
const activeTab = ref('dossier')
const activeTabIndex = computed(() => Math.max(0, tabs.findIndex((t) => t.id === activeTab.value)))

const counterState = ref({ views: 0, rating: 0 })
const animatedViews = computed(() => Math.round(counterState.value.views))
const animatedRating = computed(() => Number(counterState.value.rating).toFixed(1))
let counterAnim = null

function runCounters() {
  counterAnim?.cancel?.()
  const targetViews = Number(props.detail?.media?.viewCount) || 0
  const targetRating = Number(props.detail?.media?.rating) || 0
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    counterState.value.views = targetViews
    counterState.value.rating = targetRating
    return
  }
  counterAnim = animate(counterState.value, {
    views: targetViews,
    rating: targetRating,
    duration: 900,
    ease: 'outExpo'
  })
}

onMounted(runCounters)
onBeforeUnmount(() => {
  counterAnim?.cancel?.()
})
watch(() => props.detail?.media?.id, () => {
  activeTab.value = 'dossier'
  counterState.value = { views: 0, rating: 0 }
  runCounters()
})

function parseDurationFallback(text) {
  if (!text) return 0
  const parts = String(text).split(':').map(Number)
  if (parts.some(Number.isNaN)) return 0
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2]
  if (parts.length === 2) return parts[0] * 60 + parts[1]
  return 0
}

const sceneCards = computed(() => {
  const chapters = props.outline?.chapters
  if (chapters?.length) {
    return chapters.map((ch) => ({
      seconds: Math.max(0, Number(ch.startSeconds) || 0),
      title: ch.title,
      summary: ch.summary || '点击跳转至该剧情章节节点。'
    }))
  }
  const total = (Number.isFinite(props.videoDuration) && props.videoDuration > 0)
    ? props.videoDuration
    : Math.max(16, parseDurationFallback(props.detail?.media?.duration) || 120)
  const presets = [
    { ratio: 0, title: '开场序幕 · Opening Frame', summary: '建立影像空间基调与核心人物线索。' },
    { ratio: 0.25, title: '叙事展开 · Rising Tension', summary: '进入第一幕转折，核心冲突逐步显现。' },
    { ratio: 0.52, title: '中段推进 · Midpoint Shift', summary: '视角与节奏发生切换的关键段落。' },
    { ratio: 0.78, title: '终幕收束 · Climax & Coda', summary: '情绪张力汇聚与尾声余韵段落。' }
  ]
  return presets.map((p) => ({
    seconds: Math.floor(total * p.ratio),
    title: p.title,
    summary: p.summary
  }))
})

const currentSceneIndex = computed(() => sceneCards.value.findIndex((scene, idx) => (
  props.currentTime >= scene.seconds && props.currentTime < (sceneCards.value[idx + 1]?.seconds ?? Infinity)
)))

function moveSpotlight(event) {
  const el = event.currentTarget
  if (!el?.getBoundingClientRect) return
  const rect = el.getBoundingClientRect()
  el.style.setProperty('--sx', `${(event.clientX - rect.left).toFixed(1)}px`)
  el.style.setProperty('--sy', `${(event.clientY - rect.top).toFixed(1)}px`)
  el.style.setProperty('--s-alpha', '1')
}

function clearSpotlight(event) {
  event.currentTarget?.style?.setProperty('--s-alpha', '0')
}
</script>

<style scoped>
.film-deck {
  display: grid;
  gap: 24px;
}

.film-deck__head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
  padding-bottom: 20px;
  border-bottom: 1px solid var(--line);
}

.article-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
  font: 600 11px/1.3 var(--font-mono);
  letter-spacing: 0.07em;
  color: var(--muted);
}

.tag-accent {
  color: var(--green-deep);
}

.article-title {
  margin: 0;
  font-family: var(--font-display);
  font-size: clamp(26px, 3.2vw, 40px);
  font-weight: 700;
  line-height: 1.12;
  letter-spacing: -0.032em;
  color: var(--ink);
}

/* Morphing Sliding-Pill Segmented Control */
.film-deck__tabs {
  position: relative;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  padding: 4px;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  background: var(--paper-card);
  isolation: isolate;
}

.film-deck__pill {
  position: absolute;
  top: 4px;
  bottom: 4px;
  left: 4px;
  width: calc((100% - 8px) / 3);
  border-radius: 999px;
  background: var(--dark-room);
  box-shadow: 0 4px 14px rgba(17, 18, 20, 0.22);
  transition: transform 0.36s cubic-bezier(0.22, 1, 0.36, 1);
  z-index: -1;
}

.film-deck__tab {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 34px;
  padding: 0 14px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--muted);
  font-size: 12.5px;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  transition: color 0.22s ease;
}

.film-deck__tab small {
  font-family: var(--font-mono);
  font-size: 10px;
  opacity: 0.65;
}

.film-deck__tab.is-active {
  color: #f4f2ee;
}

.film-deck__tab.is-active small {
  color: var(--green);
  opacity: 1;
}

.film-deck__panel {
  display: grid;
  gap: 22px;
}

.article-deck {
  margin: 0;
  font-size: 16px;
  line-height: 1.75;
  color: var(--muted);
  max-width: 72ch;
}

.film-deck__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.film-deck__tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 12px;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  background: var(--paper-elevated);
  color: var(--ink);
  font: 600 11.5px/1.3 var(--font-mono);
  transition: transform 0.18s ease, background 0.18s ease, color 0.18s ease, border-color 0.18s ease;
}

.film-deck__tag span {
  color: var(--green-deep);
}

.film-deck__tag i {
  font-style: normal;
  opacity: 0.5;
  transition: transform 0.18s ease, opacity 0.18s ease;
}

.film-deck__tag:hover {
  transform: translateY(-1px);
  background: var(--dark-room);
  border-color: var(--dark-room);
  color: #f4f2ee;
}

.film-deck__tag:hover span {
  color: var(--green);
}

.film-deck__tag:hover i {
  opacity: 1;
  transform: translate(1px, -1px);
}

/* Spotlight Bento Telemetry Grid */
.film-bento-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.bento-tile,
.scene-card {
  position: relative;
  overflow: hidden;
  isolation: isolate;
  padding: 18px 20px;
  border: 1px solid var(--line-strong);
  border-radius: 10px;
  background: var(--paper-elevated);
  transition: border-color 0.22s ease, transform 0.22s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.22s ease;
}

.bento-tile::before,
.scene-card::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -1;
  pointer-events: none;
  opacity: var(--s-alpha, 0);
  background: radial-gradient(240px circle at var(--sx, 50%) var(--sy, 50%), rgba(34, 197, 94, 0.13), transparent 72%);
  transition: opacity 0.25s ease;
}

.bento-tile:hover {
  border-color: rgba(22, 163, 74, 0.48);
  transform: translateY(-2px);
  box-shadow: 0 12px 28px rgba(17, 18, 20, 0.06);
}

.bento-label {
  display: block;
  margin-bottom: 8px;
  color: var(--green-deep);
  font: 600 10.5px/1.3 var(--font-mono);
  letter-spacing: 0.07em;
}

.bento-tile strong {
  display: block;
  margin-bottom: 5px;
  color: var(--ink);
  font: 700 clamp(1.25rem, 2.2vw, 1.75rem)/1.15 var(--font-display);
  letter-spacing: -0.03em;
  font-variant-numeric: tabular-nums;
}

.bento-unit {
  font-size: 0.88rem;
  font-weight: 500;
  color: var(--muted);
}

.bento-tile small {
  color: var(--muted);
  font-size: 12.5px;
}

.bento-meter {
  margin-top: 10px;
  height: 4px;
  border-radius: 999px;
  background: var(--paper-card);
  overflow: hidden;
}

.bento-meter span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #16a34a, #22c55e);
  transition: width 0.7s cubic-bezier(0.22, 1, 0.36, 1);
}

/* Scene Reel Cards */
.film-deck__hint {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin: 0;
  color: var(--muted);
  font-size: 13.5px;
}

.film-deck__hint strong {
  color: var(--green-deep);
  font: 600 11px/1.3 var(--font-mono);
  letter-spacing: 0.05em;
  font-variant-numeric: tabular-nums;
}

.scene-reel-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.scene-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
  text-align: left;
  cursor: pointer;
}

.scene-card:hover:not(:disabled),
.scene-card.is-current {
  border-color: var(--dark-room);
  transform: translateY(-2px);
  box-shadow: 0 14px 30px rgba(17, 18, 20, 0.08);
}

.scene-card.is-current {
  border-color: var(--green-deep);
  box-shadow: inset 3px 0 0 var(--green-deep);
}

.scene-card:disabled {
  opacity: 0.55;
  cursor: default;
}

.scene-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  font: 600 10.5px/1.2 var(--font-mono);
}

.scene-card__idx {
  color: var(--green-deep);
  letter-spacing: 0.06em;
}

.scene-card__time {
  padding: 2px 7px;
  border-radius: 4px;
  background: var(--paper-card);
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}

.scene-card strong {
  color: var(--ink);
  font: 650 15.5px/1.3 var(--font-display);
  letter-spacing: -0.02em;
}

.scene-card p {
  margin: 0;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.scene-card__cta {
  margin-top: auto;
  padding-top: 4px;
  color: var(--ink);
  font: 600 11px/1.2 var(--font-mono);
}

.deck-panel-enter-active,
.deck-panel-leave-active {
  transition: opacity 0.22s ease, transform 0.24s cubic-bezier(0.22, 1, 0.36, 1);
}

.deck-panel-enter-from {
  opacity: 0;
  transform: translateY(8px);
}

.deck-panel-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}

@media (max-width: 680px) {
  .film-bento-grid,
  .scene-reel-grid {
    grid-template-columns: 1fr;
  }
  .film-deck__tabs {
    width: 100%;
  }
  .film-deck__tab {
    padding: 0 8px;
    font-size: 12px;
  }
}
</style>
