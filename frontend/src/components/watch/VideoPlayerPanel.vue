<template>
  <section v-if="detail" class="watch-panel">
    <section class="flagship-section" aria-labelledby="watch-film-title">
      <div class="sec-wrap flagship-card">
        <div class="case-meta-bar">
          <span class="case-meta-id">SCREENING ROOM // {{ detail.media.type === 'series' ? 'SERIES' : 'FILM' }} · {{ detail.media.year }}</span>
          <div class="metric-pills"><span v-for="label in [detail.media.region, detail.media.quality, detail.media.duration].filter(Boolean)" :key="label" class="metric-pill">{{ label }}</span></div>
        </div>
        <header class="flagship-title-row">
          <h1 id="watch-film-title">{{ detail.media.title }}</h1>
          <span>{{ detail.media.genres?.join(' / ') }}</span>
        </header>
        <div class="canvas-preview-frame">
          <div class="preview-hud"><span>PLAYBACK // 视频放映</span><span class="live-dot">{{ screeningState }}</span></div>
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
                <h3>该内容为会员专享</h3>
                <p>开通 Pro 后即可解锁高清视频与完整播放体验。</p>
                <button class="primary-button" type="button" @click="$emit('promote-vip')">
                  去开通会员
                </button>
              </div>
            </div>
          </div>

          <div class="preview-hud film-readout">
            <span>{{ detail.media.quality }}</span>
            <span v-if="!detail.locked" aria-label="当前时间">{{ formatTimestamp(currentTime) }}<template v-if="Number.isFinite(videoDuration) && videoDuration > 0"> / {{ formatTimestamp(videoDuration) }}</template></span>
          </div>
        </div>
        <div class="oasis-breakdown-grid">
          <div class="breakdown-col"><small>CHANNEL // 频道</small><p>{{ detail.creatorName || 'StreamFlex' }} {{ detail.creatorFollowers }}</p></div>
          <div class="breakdown-col"><small>VIEWS // 播放</small><p>{{ formatCount(detail.media.viewCount) }}</p></div>
          <div class="breakdown-col"><small>DISCUSSION // 评论</small><p>{{ formatCount(detail.commentsCount) }}</p></div>
        </div>
        <details v-if="detail.media.posterUrl" class="poster-sheet" @toggle="posterOpen = $event.target.open">
          <summary>海报切片 / POSTER STUDY</summary>
          <PosterSlicer v-if="posterOpen" :media="detail.media" />
        </details>
      </div>
    </section>
    <div class="section-boundary" aria-hidden="true"><canvas class="boundary-canvas" data-from="#16171A" data-to="#F3F1EC"></canvas></div>
    <section class="film-paper">
      <div class="reader-grid">
        <aside class="reader-toc" aria-label="影片导航">
          <div class="toc-progress-box"><span>{{ chapters.length ? '影片章节' : '片档索引' }}</span><strong>{{ chapters.length || '' }}</strong></div>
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
            </template>
          </nav>
        </aside>
        <article id="film-dossier" class="article-shell">
          <header class="article-header">
            <div class="article-meta"><span class="tag-accent">FILM NOTES</span><span>{{ detail.media.badge }}</span><span>{{ detail.media.tags?.join(' / ') }}</span></div>
            <h2 class="article-title">影片档案</h2>
            <p class="article-deck">{{ detail.media.description || detail.media.subtitle }}</p>
          </header>
          <div class="tag-row watch-panel__actions">
            <button
              class="ghost-button"
              type="button"
              data-testid="media-like"
              :aria-pressed="detail.liked"
              :disabled="togglingLike"
              @click="$emit('toggle-like')"
            >
              <i :class="detail.liked ? 'fa-solid fa-thumbs-up' : 'fa-regular fa-thumbs-up'"></i>
              {{ detail.liked ? '已点赞' : '点赞' }} · {{ detail.likeCount || 0 }}
            </button>
            <button class="ghost-button" type="button" :aria-pressed="detail.favorited" @click="$emit('toggle-favorite')">
              <i :class="detail.favorited ? 'fa-solid fa-bookmark' : 'fa-regular fa-bookmark'"></i>
              {{ detail.favorited ? '已收藏' : '收藏' }}
            </button>
            <button class="ghost-button" type="button" @click="share">
              <i class="fa-solid fa-share-nodes"></i>
              分享
            </button>
          </div>
        </article>
      </div>
    </section>
  </section>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import PosterSlicer from './PosterSlicer.vue'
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
watch(playbackUrl, (url) => {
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
  } else if (resumedMediaId === mediaId && currentTime.value > 0) {
    video.currentTime = Math.min(currentTime.value, Math.max(0, video.duration - 0.5))
  }
  // Resume once per video: from a shared ?t= link or the saved watch progress.
  if (mediaId && resumedMediaId !== mediaId) {
    resumedMediaId = mediaId
    const start = Number(props.startSeconds) || 0
    if (start > 3 && (!video.duration || start < video.duration - 5)) {
      video.currentTime = start
      toastStore.show({
        title: '继续观看',
        message: `已为你定位到 ${formatTimestamp(start)}`,
        type: 'success'
      })
    }
  }
  emit('progress', event)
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
  emit('play-started')
}

function handlePause(event) {
  isPlaying.value = false
  emit('progress', event)
}

function handleTimeUpdate(event) {
  currentTime.value = event.target.currentTime
  emit('progress', event)
}

function handleSeeking(event) {
  currentTime.value = event.target.currentTime
  emit('progress', event)
}

function handleEnded(event) {
  isPlaying.value = false
  emit('progress', event)
}

function seekTo(seconds, autoplay = false) {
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
  const target = event.target
  const tagName = target?.tagName
  // The native control bar handles its own keys; typing must never move the video.
  if (
    tagName === 'INPUT' || tagName === 'TEXTAREA' || tagName === 'SELECT' || tagName === 'VIDEO' ||
    tagName === 'BUTTON' || target?.isContentEditable
  ) {
    return
  }

  switch (event.key) {
    case ' ':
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
      event.preventDefault()
      video.currentTime = Math.max(0, video.currentTime - 5)
      break
    case 'ArrowRight':
      event.preventDefault()
      video.currentTime = Math.min(video.duration || Infinity, video.currentTime + 5)
      break
    case 'ArrowUp':
      event.preventDefault()
      video.volume = Math.min(1, Math.round((video.volume + 0.1) * 10) / 10)
      break
    case 'ArrowDown':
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
    default:
  }
}
</script>

<style scoped>
.watch-player__stage {
  position: relative;
  line-height: 0;
  background: #0b0c0e;
}

.watch-player__status {
  padding: 2rem;
  line-height: 1.5;
}

/* The whole player always fits under the header, so its controls never fall below the fold. */
.watch-player__stage > video {
  display: block;
  max-height: max(185px, calc(100svh - 255px));
  object-fit: contain;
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
