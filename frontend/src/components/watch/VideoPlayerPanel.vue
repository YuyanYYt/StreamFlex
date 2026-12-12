<template>
  <section
    v-if="detail"
    class="watch-panel"
    :class="{ 'watch-panel--wide': theaterWide, 'watch-panel--lights-off': lightsOff }"
  >
    <section class="theater-stage" :style="ambilightStyle" aria-labelledby="watch-film-title">
      <ProjectorDustField v-if="!lightsOff" variant="dark" :density="42" />
      <div class="theater-ambient" :class="{ 'is-live-glow': ambilightActive }" aria-hidden="true">
        <img :src="archivePoster(detail.media)" alt="">
        <div class="theater-ambient__live"></div>
      </div>

      <div class="theater-shell">
        <div class="theater-screen-frame">
          <div class="watch-player" :class="{ 'watch-player--locked': detail.locked }">
            <template v-if="!detail.locked">
              <div
                ref="stageRef"
                class="watch-player__stage"
                @pointermove.capture="handleTimelinePointer"
                @pointerleave="leaveTimeline"
                @pointerdown.capture="activeCue = null"
              >
                <video
                  v-if="playbackUrl"
                  :key="playbackUrl"
                  ref="videoRef"
                  controls
                  playsinline
                  preload="metadata"
                  :poster="archivePoster(detail.media)"
                  :src="playbackUrl"
                  :style="{ '--timeline-markers': timelineMarkers }"
                  @play="handlePlay"
                  @durationchange="videoDuration = $event.target.duration"
                  @loadedmetadata="handleLoadedMetadata"
                  @timeupdate="handleTimeUpdate"
                  @seeking="handleSeeking"
                  @pause="handlePause"
                  @ended="handleEnded"
                  @error="reportPlaybackError"
                />
                <div v-else class="watch-player__status" role="status">
                  <p>{{ playbackError || '正在取得播放权限…' }}</p>
                  <button v-if="playbackError" class="ghost-button" type="button" @click="retryPlayback">重试</button>
                </div>
                <div
                  v-if="playedCues.length && (!isPlaying || overControls)"
                  class="watch-player__played-markers"
                  aria-hidden="true"
                >
                  <span v-for="cue in playedCues" :key="cue.seconds" :style="{ left: `${cue.fraction * 100}%` }" />
                </div>
                <div
                  v-if="previewRequested && playbackUrl"
                  v-show="activeCue"
                  class="watch-player__preview"
                  :style="{ '--preview-position': previewPosition }"
                  role="tooltip"
                >
                  <div class="watch-player__preview-frame">
                    <video
                      ref="previewRef"
                      :key="playbackUrl"
                      :src="playbackUrl"
                      :class="{ 'watch-player__preview-frame--ready': previewStatus === 'ready' }"
                      muted
                      playsinline
                      preload="metadata"
                      aria-hidden="true"
                      @loadedmetadata="seekPreview"
                      @loadeddata="showPreviewFrame"
                      @seeked="showPreviewFrame"
                      @error="previewStatus = 'unavailable'"
                    />
                    <span v-if="previewStatus === 'unavailable'">预览图暂不可用</span>
                  </div>
                  <div v-if="activeCue" class="watch-player__preview-copy">
                    <time>{{ formatTimestamp(activeCue.seconds) }}</time>
                    <strong>{{ activeCue.title }}</strong>
                    <p v-if="activeCue.description">{{ activeCue.description }}</p>
                  </div>
                </div>
              </div>
            </template>

            <div v-else class="watch-player__locked">
              <img :src="archivePoster(detail.media)" :alt="detail.media.title">
              <div class="watch-player__locked-card">
                <span class="watch-player__locked-kicker">PRO SCREENING // 会员专享</span>
                <h3>该内容为会员专享</h3>
                <p>开通 Pro 后即可解锁高清视频与完整播放体验。</p>
                <button class="primary-button" type="button" @click="$emit('promote-vip')">
                  去开通会员
                </button>
              </div>
            </div>
          </div>
        </div>

        <header class="theater-console">
          <div class="theater-identity">
            <div class="theater-meta-line">
              <span class="live-dot">{{ screeningState }}</span>
              <span class="meta-sep">·</span>
              <span>{{ detail.media.type === 'series' ? '剧集' : '电影' }}</span>
              <span v-if="detail.media.year">· {{ detail.media.year }}</span>
              <span v-if="detail.media.region">· {{ detail.media.region }}</span>
              <span v-if="detail.media.quality" class="console-quality">{{ detail.media.quality }}</span>
              <span v-if="!detail.locked" class="film-readout" aria-label="当前时间">
                {{ formatTimestamp(currentTime) }}<template v-if="Number.isFinite(videoDuration) && videoDuration > 0"> / {{ formatTimestamp(videoDuration) }}</template>
              </span>
            </div>
            <div class="theater-title-line">
              <h1 id="watch-film-title">{{ detail.media.title }}</h1>
              <div class="theater-quick-stats">
                <span v-if="detail.media.rating != null" class="stat-rating">★ {{ Number(detail.media.rating).toFixed(1) }}</span>
                <span>{{ formatCount(detail.media.viewCount) }} 播放</span>
                <span v-if="detail.media.genres?.length">{{ detail.media.genres.join(' / ') }}</span>
              </div>
            </div>
          </div>

          <div class="theater-actions watch-panel__actions">
            <button
              class="theater-btn"
              type="button"
              data-testid="media-like"
              :aria-pressed="detail.liked"
              :disabled="togglingLike"
              @click="$emit('toggle-like')"
            >
              <i :class="detail.liked ? 'fa-solid fa-thumbs-up' : 'fa-regular fa-thumbs-up'"></i>
              <span>{{ detail.liked ? '已赞' : '点赞' }} · {{ detail.likeCount || 0 }}</span>
            </button>
            <button
              class="theater-btn"
              type="button"
              :aria-pressed="detail.favorited"
              :disabled="togglingFavorite"
              @click="$emit('toggle-favorite')"
            >
              <i :class="detail.favorited ? 'fa-solid fa-bookmark' : 'fa-regular fa-bookmark'"></i>
              <span>{{ detail.favorited ? '已收藏' : '收藏' }}</span>
            </button>
            <button class="theater-btn" type="button" @click="share">
              <i class="fa-solid fa-share-nodes"></i>
              <span>分享</span>
            </button>
            <button
              v-if="!detail.locked"
              class="theater-btn theater-btn--mode"
              type="button"
              :aria-pressed="theaterWide"
              title="切换宽幕模式 (快捷键 T)"
              @click="theaterWide = !theaterWide"
            >
              <i class="fa-solid fa-panorama"></i>
              <span>{{ theaterWide ? '标准屏' : '宽幕' }}</span>
            </button>
            <button
              v-if="!detail.locked"
              class="theater-btn"
              type="button"
              :aria-pressed="lightsOff"
              title="切换影院关灯模式 (快捷键 L)"
              @click="lightsOff = !lightsOff"
            >
              <i :class="lightsOff ? 'fa-solid fa-lightbulb' : 'fa-regular fa-lightbulb'"></i>
              <span>{{ lightsOff ? '开灯' : '关灯' }}</span>
            </button>
          </div>
        </header>

        <div v-if="chapters.length" class="theater-chapter-strip" aria-label="章节速览">
          <button
            v-for="(chapter, index) in chapters"
            :key="chapter.startSeconds + ':' + index"
            type="button"
            class="chapter-chip"
            :class="{ 'is-active': index === activeChapter }"
            :disabled="!playbackUrl"
            @click="seekTo(chapter.startSeconds, true)"
          >
            <time>{{ formatTimestamp(chapter.startSeconds) }}</time>
            <span>{{ chapter.title }}</span>
          </button>
        </div>
      </div>
    </section>

    <KineticMarquee
      theme="dark"
      :items="[
        detail.media.title,
        detail.media.quality || 'CINEMA PRINT',
        detail.media.genres?.join(' · ') || 'SCREENING ROOM',
        `${formatCount(detail.media.viewCount)} PLAYS`,
        'STREAMFLEX MULTIMODAL ARCHIVE'
      ]"
    />

    <div class="section-boundary" aria-hidden="true"><canvas class="boundary-canvas" data-from="#111215" data-to="#F3F1EC"></canvas></div>

    <section class="film-paper">
      <div class="reader-grid">
        <aside class="reader-toc" aria-label="影片导航">
          <div class="toc-progress-box"><span>{{ chapters.length ? '影片章节' : '片档索引' }}</span><strong>{{ chapters.length || '03' }}</strong></div>
          <nav class="toc-list" aria-label="片档索引与时间点">
            <template v-if="chapters.length">
              <button v-for="(chapter, index) in chapters" :key="chapter.startSeconds + ':' + index" type="button" class="toc-link"
                :class="{ 'is-active': index === activeChapter }" :aria-current="index === activeChapter ? 'step' : undefined"
                :disabled="!playbackUrl" @click="seekTo(chapter.startSeconds, true)">
                <time class="toc-idx">{{ formatTimestamp(chapter.startSeconds) }}</time>{{ chapter.title }}
              </button>
            </template>
            <template v-else>
              <a href="#film-dossier" class="toc-link" @click.prevent="scrollToSection('film-dossier')"><span class="toc-idx">01</span>影片档案</a>
              <a href="#film-discussion" class="toc-link" @click.prevent="scrollToSection('film-discussion')"><span class="toc-idx">02</span>评论区</a>
              <a v-if="detail.recommendations?.length" href="#film-recommendations" class="toc-link" @click.prevent="scrollToSection('film-recommendations')"><span class="toc-idx">03</span>相关推荐</a>
            </template>
          </nav>
        </aside>
        <article id="film-dossier" class="article-shell">
          <FilmInteractiveDeck
            :detail="detail"
            :outline="outline"
            :current-time="currentTime"
            :video-duration="videoDuration"
            :locked="detail.locked"
            :can-seek="Boolean(playbackUrl)"
            @seek="(seconds) => seekTo(seconds, true)"
          />
        </article>
      </div>
    </section>
  </section>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import KineticMarquee from '@/components/motion/KineticMarquee.vue'
import ProjectorDustField from '@/components/motion/ProjectorDustField.vue'
import FilmInteractiveDeck from './FilmInteractiveDeck.vue'
import http from '@/api/http'
import { usePlaybackAccess } from '@/composables/usePlaybackAccess'
import { useWatchStore } from '@/stores/watch'
import { useToastStore } from '@/stores/toast'
import { formatCount, formatTimestamp } from '@/utils/formatters'

const props = defineProps({
  detail: {
    type: Object,
    default: null
  },
  isAuthenticated: {
    type: Boolean,
    default: false
  },
  viewerId: {
    type: String,
    default: ''
  },
  togglingLike: {
    type: Boolean,
    default: false
  },
  togglingFavorite: {
    type: Boolean,
    default: false
  },
  startSeconds: {
    type: Number,
    default: 0
  },
  seekRequest: {
    type: Object,
    default: null
  },
  outline: {
    type: Object,
    default: null
  }
})

const emit = defineEmits([
  'toggle-favorite',
  'toggle-like',
  'promote-vip',
  'progress',
  'play-started',
  'login'
])

const toastStore = useToastStore()
const videoRef = ref(null)
const stageRef = ref(null)
const previewRef = ref(null)
const currentTime = ref(0)
const posterOpen = ref(false)
const theaterWide = ref(false)
const lightsOff = ref(false)
const ambilightActive = ref(false)
const ambilightColors = ref({ left: '22, 163, 74', top: '42, 48, 58', right: '22, 163, 74' })
const ambilightStyle = computed(() => ({
  '--ambi-left': ambilightColors.value.left,
  '--ambi-top': ambilightColors.value.top,
  '--ambi-right': ambilightColors.value.right
}))
let ambiTimer = null
let ambiCanvas = null
let ambiCtx = null
const smoothAmbi = { l: [22, 163, 74], t: [42, 48, 58], r: [22, 163, 74] }

function sampleAmbilight() {
  const video = videoRef.value
  if (!video || video.paused || video.ended || video.readyState < 2) return
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  try {
    if (!ambiCanvas) {
      ambiCanvas = document.createElement('canvas')
      ambiCanvas.width = 18
      ambiCanvas.height = 10
      ambiCtx = ambiCanvas.getContext('2d', { willReadFrequently: true })
    }
    ambiCtx.drawImage(video, 0, 0, 18, 10)
    const { data } = ambiCtx.getImageData(0, 0, 18, 10)
    const avgRegion = (x0, x1, y0, y1) => {
      let r = 0, g = 0, b = 0, n = 0
      for (let y = y0; y < y1; y++) {
        for (let x = x0; x < x1; x++) {
          const idx = (y * 18 + x) * 4
          r += data[idx]
          g += data[idx + 1]
          b += data[idx + 2]
          n++
        }
      }
      return n ? [r / n, g / n, b / n] : [30, 34, 40]
    }
    const lerpVec = (cur, target) => cur.map((v, i) => v + (target[i] - v) * 0.24)
    smoothAmbi.l = lerpVec(smoothAmbi.l, avgRegion(0, 5, 1, 9))
    smoothAmbi.t = lerpVec(smoothAmbi.t, avgRegion(4, 14, 0, 4))
    smoothAmbi.r = lerpVec(smoothAmbi.r, avgRegion(13, 18, 1, 9))
    const fmt = (vec) => vec.map(v => Math.round(Math.min(255, Math.max(18, v * 1.18)))).join(', ')
    ambilightColors.value = {
      left: fmt(smoothAmbi.l),
      top: fmt(smoothAmbi.t),
      right: fmt(smoothAmbi.r)
    }
    ambilightActive.value = true
  } catch {
    // Cross-origin media stream safely keeps static poster backdrop
    stopAmbilight()
  }
}

function startAmbilight() {
  stopAmbilight()
  if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    sampleAmbilight()
    ambiTimer = setInterval(sampleAmbilight, 220)
  }
}

function stopAmbilight() {
  if (ambiTimer) {
    clearInterval(ambiTimer)
    ambiTimer = null
  }
}
const chapters = computed(() => props.detail?.locked ? [] : props.outline?.chapters || [])
const activeChapter = computed(() => chapters.value.findIndex((chapter, index) => (
  currentTime.value >= chapter.startSeconds && currentTime.value < (chapters.value[index + 1]?.startSeconds ?? Infinity)
)))
function scrollToSection(id) { document.getElementById(id)?.scrollIntoView({ block: 'start' }) }

const videoDuration = ref(0)
const isPlaying = ref(false)
const overControls = ref(false)
const activeCue = ref(null)
const previewRequested = ref(false)
const previewStatus = ref('loading')
const supportsTimelineMarkers = CSS.supports('selector(video::-webkit-media-controls-timeline)')
// Desktop Chromium has a 16px timeline gutter and a 6px thumb radius.
const timelineInset = 22
const timelineBottom = 22
const timelineCues = computed(() => {
  const duration = videoDuration.value
  if (!supportsTimelineMarkers || !Number.isFinite(duration) || duration <= 0) {
    return []
  }
  const bySecond = new Map()
  for (const item of props.outline?.chapters ?? []) {
    if (item.startSeconds > 0 && item.startSeconds < duration) {
      bySecond.set(item.startSeconds, { title: item.title, description: item.summary })
    }
  }
  for (const item of props.outline?.highlights ?? []) {
    if (item.startSeconds >= 0 && item.startSeconds < duration) {
      bySecond.set(item.startSeconds, {
        title: item.title,
        description: item.reason || bySecond.get(item.startSeconds)?.description
      })
    }
  }
  return [...bySecond].map(([seconds, cue]) => ({ ...cue, seconds, fraction: seconds / duration }))
})
const timelineMarkers = computed(() => timelineCues.value
  .map(({ fraction }) => `radial-gradient(circle at ${fraction * 100}% 50%, white 1.75px, transparent 2.25px)`)
  .join(', ') || null)
const playedCues = computed(() => timelineCues.value.filter(cue => cue.seconds < currentTime.value))
const previewPosition = computed(() => {
  const fraction = activeCue.value?.fraction ?? 0
  return `calc(${fraction * 100}% + ${timelineInset * (1 - 2 * fraction)}px)`
})
let resumedMediaId = ''
let pendingSeek = null
let wasPlayingBeforeRenewal = false
const playbackSelection = computed(() => {
  const mediaId = props.detail?.media?.id
  return mediaId && !props.detail.locked
    ? JSON.stringify([mediaId, props.detail.playbackRevision, props.viewerId])
    : ''
})
const {
  url: playbackUrl,
  error: playbackError,
  retry: retryPlayback,
  reportError: reportPlaybackError
} = usePlaybackAccess(playbackSelection, (selection, signal) => {
  const [mediaId] = JSON.parse(selection)
  return http.post(`/media/${encodeURIComponent(mediaId)}/playback`, null, { signal })
})

const screeningState = computed(() => {
  if (props.detail?.locked) return '会员专享'
  if (playbackError.value) return '播放异常'
  if (!playbackUrl.value) return '正在准备'
  if (isPlaying.value) return '正在播放'
  return currentTime.value > 0 ? '已暂停' : '待映'
})

const playbackStore = useWatchStore()
watch(playbackUrl, (url, previousUrl) => {
  stopAmbilight()
  wasPlayingBeforeRenewal = Boolean(previousUrl && url && isPlaying.value)
  playbackStore.playbackUrl = url || ''
  videoDuration.value = 0
  isPlaying.value = false
  leaveTimeline()
  previewRequested.value = false
  previewStatus.value = 'loading'
})
watch(timelineCues, () => { activeCue.value = null })
watch(activeCue, seekPreview, { flush: 'post' })

watch(
  () => props.seekRequest?.nonce,
  () => {
    if (props.seekRequest) {
      seekTo(props.seekRequest.seconds, true)
    }
  }
)

watch(lightsOff, (dimmed) => {
  document.body.classList.toggle('is-cinema-lights-off', dimmed)
})

watch(
  () => props.detail?.media?.id,
  () => {
    currentTime.value = 0
    posterOpen.value = false
    pendingSeek = null
  }
)

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  stopAmbilight()
  document.body.classList.remove('is-cinema-lights-off')
  window.removeEventListener('keydown', handleKeydown)
})

function handleLoadedMetadata(event) {
  const video = event.target
  const mediaId = props.detail?.media?.id
  if (pendingSeek) {
    const { seconds, autoplay } = pendingSeek
    pendingSeek = null
    resumedMediaId = mediaId
    seekTo(seconds, autoplay)
  } else if (resumedMediaId === mediaId && Number.isFinite(currentTime.value) && currentTime.value > 0) {
    video.currentTime = Number.isFinite(video.duration)
      ? Math.min(currentTime.value, Math.max(0, video.duration - 0.5))
      : currentTime.value
    if (wasPlayingBeforeRenewal) {
      wasPlayingBeforeRenewal = false
      video.play().catch(() => {})
    }
  }
  // Resume once per video: from a shared ?t= link or the saved watch progress.
  if (mediaId && resumedMediaId !== mediaId) {
    resumedMediaId = mediaId
    const start = Number(props.startSeconds) || 0
    if (Number.isFinite(start) && start > 3 && (!video.duration || start < video.duration - 5)) {
      video.currentTime = start
      toastStore.show({
        title: '继续观看',
        message: `已为你定位到 ${formatTimestamp(start)}`,
        type: 'success'
      })
    }
  }
  emit('progress', event, props.viewerId)
}

function handleTimelinePointer(event) {
  const player = videoRef.value
  if (!player || !timelineCues.value.length || event.pointerType !== 'mouse' || document.fullscreenElement) {
    leaveTimeline()
    return
  }
  const bounds = player.getBoundingClientRect()
  const fromBottom = bounds.bottom - event.clientY
  overControls.value = fromBottom >= 0 && fromBottom < 68
  let closest = null
  if (!event.buttons && Math.abs(fromBottom - timelineBottom) <= 7) {
    let nearestDistance = 9
    for (const cue of timelineCues.value) {
      const center = bounds.left + timelineInset + (bounds.width - 2 * timelineInset) * cue.fraction
      const distance = Math.abs(event.clientX - center)
      if (distance < nearestDistance) {
        closest = cue
        nearestDistance = distance
      }
    }
  }
  activeCue.value = closest
  if (closest) {
    previewRequested.value = true
  }
}

function leaveTimeline() {
  activeCue.value = null
  overControls.value = false
}

function seekPreview() {
  const video = previewRef.value
  const cue = activeCue.value
  if (!cue || video?.error) {
    return
  }
  previewStatus.value = 'loading'
  if (video && video.readyState >= 1) {
    if (Math.abs(video.currentTime - cue.seconds) > 0.01) {
      video.currentTime = cue.seconds
    }
    showPreviewFrame()
  }
}

function showPreviewFrame() {
  const video = previewRef.value
  const cue = activeCue.value
  if (cue && video && !video.seeking && video.readyState >= 2 &&
    Math.abs(video.currentTime - cue.seconds) <= 0.01) {
    previewStatus.value = 'ready'
  }
}

function handlePlay() {
  isPlaying.value = true
  startAmbilight()
  emit('play-started')
}

function handlePause(event) {
  isPlaying.value = false
  stopAmbilight()
  emit('progress', event, props.viewerId)
}

function handleTimeUpdate(event) {
  currentTime.value = event.target.currentTime
  emit('progress', event, props.viewerId)
}

function handleSeeking(event) {
  currentTime.value = event.target.currentTime
  emit('progress', event, props.viewerId)
}

function handleEnded(event) {
  isPlaying.value = false
  stopAmbilight()
  emit('progress', event, props.viewerId)
}

function seekTo(seconds, autoplay = false) {
  if (!Number.isFinite(seconds)) return
  const video = videoRef.value
  if (!video || video.readyState < 1) {
    pendingSeek = { seconds, autoplay }
    return
  }
  const upperBound = Number.isFinite(video.duration) ? Math.max(0, video.duration - 0.5) : seconds
  video.currentTime = Math.max(0, Math.min(seconds, upperBound))
  if (autoplay) {
    video.play().catch(() => {})
  }
  const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'
  stageRef.value?.scrollIntoView({ behavior, block: 'center' })
}

function toggleFullscreen() {
  const video = videoRef.value
  if (!video) {
    return
  }
  if (document.fullscreenElement) {
    document.exitFullscreen?.()
  } else {
    video.requestFullscreen?.().catch(() => {})
  }
}

async function share() {
  const url = new URL(window.location.href)
  url.search = ''
  if (currentTime.value > 5) {
    url.searchParams.set('t', String(Math.floor(currentTime.value)))
  }
  try {
    await navigator.clipboard.writeText(url.toString())
    toastStore.success(
      currentTime.value > 5 ? `链接已复制，将从 ${formatTimestamp(currentTime.value)} 开始播放` : '链接已复制',
      '分享'
    )
  } catch (error) {
    toastStore.error('复制失败，请手动复制地址栏链接')
  }
}

function handleKeydown(event) {
  const video = videoRef.value
  if (!video || event.ctrlKey || event.metaKey || event.altKey) {
    return
  }
  if (document.querySelector('dialog[open]')) {
    return
  }
  const target = event.target
  const tagName = target?.tagName
  // The native control bar, links, interactive roles, and floating AI assistant handle their own keys.
  if (
    tagName === 'INPUT' || tagName === 'TEXTAREA' || tagName === 'SELECT' || tagName === 'VIDEO' ||
    tagName === 'BUTTON' || tagName === 'A' || target?.isContentEditable ||
    target?.closest?.('a, button, summary, [role="button"], [role="slider"], [role="tab"], .floating-ai')
  ) {
    return
  }

  const stageRect = stageRef.value?.getBoundingClientRect?.()
  const stageInView = Boolean(stageRect && stageRect.bottom > 80 && stageRect.top < window.innerHeight - 60)

  switch (event.key) {
    case ' ':
      if (!stageInView) return
      event.preventDefault()
      if (video.paused) {
        video.play().catch(() => {})
      } else {
        video.pause()
      }
      break
    case 'k':
    case 'K':
      event.preventDefault()
      if (video.paused) {
        video.play().catch(() => {})
      } else {
        video.pause()
      }
      break
    case 'ArrowLeft':
      if (!stageInView || video.readyState < 1) return
      event.preventDefault()
      video.currentTime = Math.max(0, video.currentTime - 5)
      break
    case 'ArrowRight':
      if (!stageInView || video.readyState < 1 || !Number.isFinite(video.duration)) return
      event.preventDefault()
      video.currentTime = Math.min(video.duration, video.currentTime + 5)
      break
    case 'ArrowUp':
      if (!stageInView) return
      event.preventDefault()
      video.volume = Math.min(1, Math.round((video.volume + 0.1) * 10) / 10)
      break
    case 'ArrowDown':
      if (!stageInView) return
      event.preventDefault()
      video.volume = Math.max(0, Math.round((video.volume - 0.1) * 10) / 10)
      break
    case 'm':
    case 'M':
      video.muted = !video.muted
      break
    case 'f':
    case 'F':
      toggleFullscreen()
      break
    case 't':
    case 'T':
      theaterWide.value = !theaterWide.value
      break
    case 'l':
    case 'L':
      lightsOff.value = !lightsOff.value
      break
    default:
  }
}
</script>

<style scoped>
.watch-player__stage {
  position: relative;
  line-height: 0;
  background: #050608;
}

.watch-player__status {
  padding: 2rem;
  line-height: 1.5;
}

/* Screen-first theater proportion: fills the viewport while keeping controls and console visible. */
.watch-player__stage > video {
  display: block;
  width: 100%;
  aspect-ratio: 16 / 9;
  max-height: max(260px, calc(100svh - 172px));
  object-fit: contain;
  background: #050608;
}

.watch-panel--wide .watch-player__stage > video {
  max-height: max(300px, calc(100svh - 108px));
}

.watch-player__stage video::-webkit-media-controls-timeline {
  background-image: var(--timeline-markers, none);
  background-origin: content-box;
  /* Center on the native track along the thumb's usable travel. */
  background-size: calc(100% - 12px) 6px;
  background-position: center;
  background-repeat: no-repeat;
}

.watch-player__played-markers {
  position: absolute;
  inset-inline: 22px;
  bottom: 22px;
  pointer-events: none;
}

.watch-player__played-markers > span {
  position: absolute;
  width: 5px;
  height: 5px;
  transform: translate(-50%, -50%);
  border: 1px solid #383838;
  border-radius: 50%;
  background: #fff;
}

.watch-player__preview {
  --preview-width: min(15rem, calc(100% - 16px));
  position: absolute;
  z-index: 1;
  bottom: 3.5rem;
  left: clamp(
    calc(var(--preview-width) / 2 + 8px),
    var(--preview-position),
    calc(100% - var(--preview-width) / 2 - 8px)
  );
  width: var(--preview-width);
  transform: translateX(-50%);
  overflow: hidden;
  border: 1px solid #ffffff24;
  border-radius: 3px;
  background: #171717;
  color: #fff;
  box-shadow: 0 4px 16px #0008;
  font-size: 0.82rem;
  line-height: 1.5;
  pointer-events: none;
}

.watch-player__preview-frame {
  display: grid;
  place-items: center;
  aspect-ratio: 16 / 9;
  background: #0b0b0b;
}

.watch-player__preview-frame > video {
  display: none;
  background: #0b0b0b;
}

.watch-player__preview-frame > .watch-player__preview-frame--ready {
  display: block;
}

.watch-player__preview-copy {
  padding: 0.55rem 0.7rem;
}

.watch-player__preview-copy time {
  margin-right: 0.45rem;
  color: #c3c3c3;
  font-variant-numeric: tabular-nums;
}

.watch-player__preview-copy p {
  margin: 0.25rem 0 0;
}

.watch-panel__actions {
  margin-top: 1.2rem;
}
</style>

<style scoped src="./screening-room.css"></style>
<style scoped src="./film-exhibit.css"></style>
