<template>
  <section v-if="detail" class="watch-panel">
    <div class="watch-player" :class="{ 'watch-player--locked': detail.locked }">
      <template v-if="!detail.locked">
        <div ref="stageRef" class="watch-player__stage">
          <video
            v-if="playbackUrl"
            :key="playbackUrl"
            ref="videoRef"
            controls
            playsinline
            preload="metadata"
            :poster="detail.media.posterUrl"
            :src="playbackUrl"
            :style="{ '--chapter-markers': chapterMarkers }"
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
        </div>
      </template>

      <div v-else class="watch-player__locked">
        <img :src="detail.media.posterUrl" :alt="detail.media.title">
        <div class="watch-player__locked-card">
          <h3>该内容为会员专享</h3>
          <p>开通 Pro 后即可解锁高清视频与完整播放体验。</p>
          <button class="primary-button" type="button" @click="$emit('promote-vip')">
            去开通会员
          </button>
        </div>
      </div>
    </div>

    <div class="watch-panel__meta">
      <div>
        <p class="eyebrow">{{ detail.media.year }} · {{ detail.media.region }} · {{ detail.media.quality }}</p>
        <h1>{{ detail.media.title }}</h1>
        <p class="watch-panel__description">{{ detail.media.description }}</p>
        <div class="tag-row tag-row--light">
          <span v-for="tag in detail.media.tags" :key="tag" class="tag-chip tag-chip--light">#{{ tag }}</span>
        </div>
        <div class="tag-row watch-panel__actions">
          <button
            class="ghost-button"
            type="button"
            data-testid="media-like"
            :disabled="togglingLike"
            @click="$emit('toggle-like')"
          >
            <i :class="detail.liked ? 'fa-solid fa-thumbs-up' : 'fa-regular fa-thumbs-up'"></i>
            {{ detail.liked ? '已点赞' : '点赞' }} · {{ detail.likeCount || 0 }}
          </button>
          <button class="ghost-button" type="button" @click="$emit('toggle-favorite')">
            <i :class="detail.favorited ? 'fa-solid fa-bookmark' : 'fa-regular fa-bookmark'"></i>
            {{ detail.favorited ? '已收藏' : '收藏' }}
          </button>
          <button class="ghost-button" type="button" @click="share">
            <i class="fa-solid fa-share-nodes"></i>
            分享
          </button>
        </div>
      </div>

      <div class="watch-panel__sidebar">
        <div class="watch-metric">
          <span>频道</span>
          <strong>{{ detail.creatorName }}</strong>
          <small>{{ detail.creatorFollowers }}</small>
        </div>
        <div class="watch-metric">
          <span>评论数</span>
          <strong>{{ detail.commentsCount }}</strong>
          <small>{{ detail.media.badge }}</small>
        </div>
        <div class="watch-metric">
          <span>播放量</span>
          <strong>{{ detail.media.viewCount }}</strong>
          <small>热度持续上升</small>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import http from '@/api/http'
import { usePlaybackAccess } from '@/composables/usePlaybackAccess'
import { useToastStore } from '@/stores/toast'
import { formatTimestamp } from '@/utils/formatters'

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
  chapters: {
    type: Array,
    default: () => []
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
const currentTime = ref(0)
const videoDuration = ref(0)
const chapterMarkers = computed(() => {
  const duration = videoDuration.value
  if (!Number.isFinite(duration) || duration <= 0) {
    return null
  }
  const starts = new Set(props.chapters.map(chapter => chapter.startSeconds))
  return [...starts]
    .filter(second => Number.isFinite(second) && second > 0 && second < duration)
    .map(second => `radial-gradient(circle at ${second / duration * 100}% 50%, white 1.5px, transparent 2px)`)
    .join(', ') || null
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

watch(playbackUrl, () => {
  videoDuration.value = 0
})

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

function handlePlay() {
  emit('play-started')
}

function handlePause(event) {
  emit('progress', event)
}

function handleTimeUpdate(event) {
  currentTime.value = event.target.currentTime
  emit('progress', event)
}

function handleSeeking(event) {
  currentTime.value = event.target.currentTime
  // Keeps chapter highlighting and saved progress in step even while paused.
  emit('progress', event)
}

function handleEnded(event) {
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
  stageRef.value?.scrollIntoView({ behavior: 'smooth', block: 'center' })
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
  line-height: 0;
  background: #020617;
}

.watch-player__status {
  padding: 2rem;
  line-height: 1.5;
}

/* The whole player always fits under the header, so its controls never fall below the fold. */
.watch-player__stage video {
  display: block;
  max-height: calc(100vh - var(--header-height) - 3.5rem);
  object-fit: contain;
}

.watch-player__stage video::-webkit-media-controls-timeline {
  background-image: var(--chapter-markers, none);
  background-origin: content-box;
  /* Match the thumb's travel and let the dots peek below the played track. */
  background-size: calc(100% - 12px) 6px;
  background-position: center calc(50% + 2px);
  background-repeat: no-repeat;
}

.watch-panel__actions {
  margin-top: 1.2rem;
}
</style>
