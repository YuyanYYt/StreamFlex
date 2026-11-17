<template>
  <section v-if="detail" class="watch-panel">
    <div class="watch-player" :class="{ 'watch-player--locked': detail.locked }">
      <template v-if="!detail.locked">
        <div ref="stageRef" class="watch-player__stage">
          <video
            ref="videoRef"
            controls
            playsinline
            preload="metadata"
            :poster="detail.media.posterUrl"
            :src="detail.media.videoUrl"
            @play="handlePlay"
            @playing="playing = true"
            @waiting="playing = false"
            @loadedmetadata="handleLoadedMetadata"
            @timeupdate="handleTimeUpdate"
            @seeking="handleSeeking"
            @pause="handlePause"
            @ended="handleEnded"
          />
          <DanmakuLayer
            v-show="danmakuEnabled"
            ref="danmakuRef"
            :items="danmaku"
            :current-time="currentTime"
            :playing="playing"
          />
        </div>

        <div class="watch-toolbar">
          <button
            class="watch-toolbar__button"
            type="button"
            data-testid="danmaku-toggle"
            :class="{ 'watch-toolbar__button--active': danmakuEnabled }"
            :title="danmakuEnabled ? '关闭弹幕' : '开启弹幕'"
            @click="toggleDanmaku"
          >
            <i class="fa-solid fa-comment-dots"></i>
            弹幕 {{ danmakuEnabled ? '开' : '关' }}
          </button>

          <form class="watch-toolbar__danmaku" @submit.prevent="submitDanmaku">
            <button
              v-for="color in danmakuColors"
              :key="color"
              class="watch-toolbar__color"
              type="button"
              :class="{ 'watch-toolbar__color--active': color === danmakuColor }"
              :style="{ background: color }"
              :aria-label="`弹幕颜色 ${color}`"
              @click="danmakuColor = color"
            ></button>
            <input
              v-model="danmakuDraft"
              data-testid="danmaku-input"
              type="text"
              maxlength="60"
              :placeholder="isAuthenticated ? '发个弹幕，见证当下' : '登录后发送弹幕'"
              @focus="handleDanmakuFocus"
            >
            <button
              class="watch-toolbar__send"
              data-testid="danmaku-send"
              type="submit"
              :disabled="sendingDanmaku || !danmakuDraft.trim()"
            >
              发送
            </button>
          </form>

          <label class="watch-toolbar__select" title="播放速度">
            <i class="fa-solid fa-gauge-high"></i>
            <select v-model.number="playbackRate" data-testid="playback-rate" aria-label="播放速度">
              <option v-for="rate in playbackRates" :key="rate" :value="rate">{{ rate }}x</option>
            </select>
          </label>

          <button
            class="watch-toolbar__button"
            type="button"
            :class="{ 'watch-toolbar__button--active': autoplayNext }"
            title="播完自动播放下一个推荐"
            @click="toggleAutoplayNext"
          >
            <i class="fa-solid fa-forward-step"></i>
            连播
          </button>

          <button
            v-if="pictureInPictureSupported"
            class="watch-toolbar__button"
            type="button"
            title="画中画"
            @click="togglePictureInPicture"
          >
            <i class="fa-solid fa-clone"></i>
            画中画
          </button>

          <button class="watch-toolbar__button" type="button" title="全屏并保留弹幕（F）" @click="toggleFullscreen">
            <i class="fa-solid fa-expand"></i>
            全屏
          </button>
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
          <small>{{ detail.danmakuCount || 0 }} 条弹幕</small>
        </div>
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
  </section>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import DanmakuLayer from '@/components/watch/DanmakuLayer.vue'
import { useToastStore } from '@/stores/toast'
import { formatTimestamp } from '@/utils/formatters'

const DANMAKU_STORAGE_KEY = 'streamflex-danmaku-enabled'
const RATE_STORAGE_KEY = 'streamflex-playback-rate'
const AUTOPLAY_STORAGE_KEY = 'streamflex-autoplay-next'

const props = defineProps({
  detail: {
    type: Object,
    default: null
  },
  danmaku: {
    type: Array,
    default: () => []
  },
  isAuthenticated: {
    type: Boolean,
    default: false
  },
  sendingDanmaku: {
    type: Boolean,
    default: false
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
  }
})

const emit = defineEmits([
  'toggle-favorite',
  'toggle-like',
  'promote-vip',
  'progress',
  'play-started',
  'ended',
  'send-danmaku',
  'login'
])

const toastStore = useToastStore()
const danmakuColors = ['#ffffff', '#fde047', '#fb7185', '#38bdf8', '#4ade80']
const playbackRates = [0.5, 0.75, 1, 1.25, 1.5, 2]
const videoRef = ref(null)
const stageRef = ref(null)
const danmakuRef = ref(null)
const currentTime = ref(0)
const playing = ref(false)
const danmakuDraft = ref('')
const danmakuColor = ref(danmakuColors[0])
const danmakuEnabled = ref(readFlag(DANMAKU_STORAGE_KEY, true))
const autoplayNext = ref(readFlag(AUTOPLAY_STORAGE_KEY, false))
const playbackRate = ref(readRate())
const pictureInPictureSupported = typeof document !== 'undefined' && Boolean(document.pictureInPictureEnabled)
let resumedMediaId = ''

watch(playbackRate, (rate) => {
  if (videoRef.value) {
    videoRef.value.playbackRate = rate
  }
  writeStorage(RATE_STORAGE_KEY, String(rate))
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
    playing.value = false
    danmakuRef.value?.clear()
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
  video.playbackRate = playbackRate.value
  const mediaId = props.detail?.media?.id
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
  playing.value = true
  emit('play-started')
}

function handlePause(event) {
  playing.value = false
  emit('progress', event)
}

function handleTimeUpdate(event) {
  currentTime.value = event.target.currentTime
  emit('progress', event)
}

function handleSeeking(event) {
  currentTime.value = event.target.currentTime
  danmakuRef.value?.clear()
}

function handleEnded(event) {
  playing.value = false
  emit('progress', event)
  emit('ended', { autoplayNext: autoplayNext.value })
}

function seekTo(seconds, autoplay = false) {
  const video = videoRef.value
  if (!video) {
    return
  }
  const upperBound = Number.isFinite(video.duration) ? Math.max(0, video.duration - 0.5) : seconds
  video.currentTime = Math.max(0, Math.min(seconds, upperBound))
  if (autoplay) {
    video.play().catch(() => {})
  }
  stageRef.value?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function toggleDanmaku() {
  danmakuEnabled.value = !danmakuEnabled.value
  writeStorage(DANMAKU_STORAGE_KEY, String(danmakuEnabled.value))
}

function toggleAutoplayNext() {
  autoplayNext.value = !autoplayNext.value
  writeStorage(AUTOPLAY_STORAGE_KEY, String(autoplayNext.value))
  toastStore.success(autoplayNext.value ? '播完后将自动播放下一个推荐' : '已关闭自动连播', '连播')
}

function handleDanmakuFocus(event) {
  if (!props.isAuthenticated) {
    event.target.blur()
    emit('login')
  }
}

function submitDanmaku() {
  const content = danmakuDraft.value.trim()
  if (!content) {
    return
  }
  if (!props.isAuthenticated) {
    emit('login')
    return
  }
  emit('send-danmaku', {
    content,
    timeSeconds: Math.round(currentTime.value * 10) / 10,
    color: danmakuColor.value,
    // Called by the parent once the server accepted it.
    onSent: (item) => {
      danmakuDraft.value = ''
      if (danmakuEnabled.value) {
        danmakuRef.value?.showNow(item)
      }
    }
  })
}

async function togglePictureInPicture() {
  const video = videoRef.value
  if (!video) {
    return
  }
  try {
    if (document.pictureInPictureElement) {
      await document.exitPictureInPicture()
    } else {
      await video.requestPictureInPicture()
    }
  } catch (error) {
    toastStore.error('当前浏览器暂时无法进入画中画')
  }
}

function toggleFullscreen() {
  const stage = stageRef.value
  if (!stage) {
    return
  }
  if (document.fullscreenElement) {
    document.exitFullscreen?.()
  } else {
    stage.requestFullscreen?.().catch(() => {})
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

function readFlag(key, fallback) {
  try {
    const stored = localStorage.getItem(key)
    return stored === null ? fallback : stored === 'true'
  } catch (error) {
    return fallback
  }
}

function readRate() {
  try {
    const stored = Number(localStorage.getItem(RATE_STORAGE_KEY))
    return playbackRates.includes(stored) ? stored : 1
  } catch (error) {
    return 1
  }
}

function writeStorage(key, value) {
  try {
    localStorage.setItem(key, value)
  } catch (error) {
    // Preferences are a convenience; playback works without them.
  }
}
</script>

<style scoped>
.watch-player__stage {
  position: relative;
  line-height: 0;
  background: #020617;
}

.watch-player__stage video {
  display: block;
}

.watch-player__stage:fullscreen {
  display: flex;
  align-items: center;
  justify-content: center;
}

.watch-player__stage:fullscreen video {
  width: 100vw;
  height: 100vh;
  aspect-ratio: auto;
}

.watch-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem;
  padding: 0.75rem 1rem;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(15, 23, 42, 0.92);
}

.watch-toolbar__button,
.watch-toolbar__select,
.watch-toolbar__send {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  min-height: 2.3rem;
  padding: 0.45rem 0.85rem;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.86);
  font-size: 0.88rem;
  font-weight: 700;
  cursor: pointer;
  transition: background 0.2s ease, transform 0.2s ease;
}

.watch-toolbar__button:hover,
.watch-toolbar__send:hover:not(:disabled) {
  transform: translateY(-1px);
  background: rgba(255, 255, 255, 0.16);
}

.watch-toolbar__button--active {
  border-color: transparent;
  color: #0f172a;
  background: rgba(255, 255, 255, 0.92);
}

.watch-toolbar__button--active:hover {
  background: #ffffff;
}

.watch-toolbar__select select {
  border: none;
  outline: none;
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}

.watch-toolbar__select option {
  color: #0f172a;
}

.watch-toolbar__danmaku {
  flex: 1 1 260px;
  display: flex;
  align-items: center;
  gap: 0.45rem;
  min-width: 0;
  padding: 0.25rem 0.3rem 0.25rem 0.75rem;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.08);
}

.watch-toolbar__danmaku input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  color: white;
  font-size: 0.92rem;
}

.watch-toolbar__danmaku input::placeholder {
  color: rgba(255, 255, 255, 0.5);
}

.watch-toolbar__color {
  flex: none;
  width: 0.95rem;
  height: 0.95rem;
  padding: 0;
  border: 2px solid rgba(15, 23, 42, 0.9);
  border-radius: 999px;
  cursor: pointer;
  opacity: 0.55;
}

.watch-toolbar__color--active {
  opacity: 1;
  box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.85);
}

.watch-toolbar__send {
  min-height: 2rem;
  border-color: transparent;
  color: #0f172a;
  background: rgba(255, 255, 255, 0.92);
}

.watch-toolbar__send:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

@media (max-width: 720px) {
  .watch-toolbar__color {
    display: none;
  }
}
</style>
