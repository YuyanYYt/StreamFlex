<template>
  <div ref="pageRef" class="page-stack screening-page">
    <div v-if="watchStore.loading" class="page-status" role="status">正在加载影片…</div>
    <template v-else-if="watchStore.detail">
      <VideoPlayerPanel
        :detail="watchStore.detail"
        :is-authenticated="authStore.isAuthenticated"
        :viewer-id="authStore.user?.id || ''"
        :toggling-like="watchStore.togglingLike"
        :toggling-favorite="watchStore.togglingFavorite"
        :start-seconds="startSeconds"
        :seek-request="watchStore.seekRequest"
        :outline="outline"
        @toggle-favorite="toggleFavorite"
        @toggle-like="toggleLike"
        @promote-vip="promoteVip"
        @progress="handleProgress"
        @play-started="handlePlayStarted"
        @login="goLogin"
      />

      <section id="film-discussion" class="screening-section" data-scroll-reveal>
        <SectionHeader
          title="评论区"
          :description="`${watchStore.detail.commentsCount} 条评论`"
        >
          <template #action>
            <div class="tag-row">
              <button
                v-for="option in commentSortOptions"
                :key="option.value"
                class="filter-chip"
                type="button"
                :data-testid="`comment-sort-${option.value}`"
                :class="{ 'filter-chip--active': watchStore.commentSort === option.value }"
                @click="changeCommentSort(option.value)"
              >
                {{ option.label }}
              </button>
            </div>
          </template>
        </SectionHeader>
        <CommentComposer
          v-model="watchStore.commentDrafts[commentDraftKey]"
          :is-authenticated="authStore.isAuthenticated"
          :loading="watchStore.submittingComment"
          @submit="submitComment"
          @login="goLogin"
        />
        <div v-if="watchStore.commentsError" role="alert" class="page-status">
          {{ watchStore.commentsError }}
          <button class="ghost-button" type="button" @click="watchStore.fetchComments(route.params.id)">重新加载评论</button>
        </div>
        <CommentList v-if="!watchStore.commentsError || watchStore.comments.length"
          :comments="watchStore.comments"
          :is-authenticated="authStore.isAuthenticated"
          :liking-ids="watchStore.likingCommentIds"
          :deleting-ids="watchStore.deletingCommentIds"
          :replying="watchStore.submittingComment"
          @toggle-like="toggleCommentLike"
          @delete="deleteComment"
          @reply="submitReply"
          @login="goLogin"
        />
      </section>

      <section v-if="watchStore.detail.recommendations?.length" id="film-recommendations" class="screening-section" data-scroll-reveal>
        <SectionHeader title="相关推荐" description="继续留在这个影像世界里探索。" />
        <MediaGrid :items="watchStore.detail.recommendations" />
      </section>
    </template>
    <section v-else-if="loadError" class="screening-section screening-error" role="alert">
      <span class="screening-error__eyebrow">SCREENING ROOM // UNAVAILABLE</span>
      <h1>{{ loadError }}</h1>
      <p>请检查网络连接，或返回片库浏览其他正在放映的内容。</p>
      <div class="tag-row">
        <button class="primary-button" type="button" @click="loadMedia(route.params.id)">重新加载</button>
        <RouterLink class="ghost-button" to="/Flex/movies">返回片库</RouterLink>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import CommentComposer from '@/components/watch/CommentComposer.vue'
import CommentList from '@/components/watch/CommentList.vue'
import VideoPlayerPanel from '@/components/watch/VideoPlayerPanel.vue'
import MediaGrid from '@/components/shared/MediaGrid.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { useScrollReveal } from '@/composables/useScrollReveal'
import {
  REALTIME_EVENTS,
  debounceRefresh,
  matchesMedia,
  useRealtimeRefresh
} from '@/composables/useRealtimeRefresh'
import { useAuthStore } from '@/stores/auth'
import { useProfileStore } from '@/stores/profile'
import { useToastStore } from '@/stores/toast'
import { useWatchStore } from '@/stores/watch'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const watchStore = useWatchStore()
const profileStore = useProfileStore()
const toastStore = useToastStore()
const pageRef = ref(null)
const loadError = ref('')
useScrollReveal(pageRef, () => watchStore.detail?.media?.id)
const commentDraftKey = computed(() => JSON.stringify([authStore.user?.id, route.params.id]))
const outline = computed(() => {
  const current = watchStore.outline
  return !watchStore.detail?.locked && current?.ready && current.mediaId === watchStore.detail?.media?.id ? current : null
})
const commentSortOptions = [
  { value: 'latest', label: '最新' },
  { value: 'hot', label: '最热' }
]
// A shared ?t= link wins over the saved watch progress.
const startSeconds = computed(() => {
  const fromLink = Number(route.query.t)
  if (Number.isFinite(fromLink) && fromLink > 0) {
    return fromLink
  }
  return Number(watchStore.detail?.resumeSeconds) || 0
})
const lastRequestedSecond = ref(0)
let selectionGeneration = 0
let mounted = true
const trackedViewMediaId = ref('')
const completionTrackedMediaId = ref('')
const latestPlayback = ref({
  mediaId: '',
  progressSeconds: 0,
  durationSeconds: 0
})
const refreshDetail = debounceRefresh((mediaId) => {
  if (mediaId) {
    watchStore.fetchDetail(mediaId).catch(() => {})
  }
})
watch([() => authStore.user?.id, () => authStore.isVip], () => {
  const mediaId = route.params.id
  refreshDetail(mediaId)
  watchStore.outline = null
  if (mediaId) watchStore.fetchOutline(mediaId).catch(() => {})
})
const refreshComments = debounceRefresh((mediaId) => {
  if (mediaId) {
    watchStore.fetchComments(mediaId).catch(() => {})
  }
})

useRealtimeRefresh((event) => {
  const mediaId = route.params.id?.toString()
  if (!mediaId || !matchesMedia(event, mediaId)) {
    return
  }

  if (event.type === REALTIME_EVENTS.MEDIA_CHANGED || event.type === REALTIME_EVENTS.MEDIA_METRICS_CHANGED) {
    refreshDetail(mediaId)
  }

  if (event.type === REALTIME_EVENTS.COMMENTS_CHANGED) {
    refreshComments(mediaId)
  }

  if (event.type === REALTIME_EVENTS.KNOWLEDGE_CHANGED && event.payload?.status === 'READY') {
    watchStore.fetchOutline(mediaId).catch(() => {})
  }
})

watch(
  () => route.params.id,
  async (mediaId) => {
    const generation = ++selectionGeneration
    if (!mediaId) {
      return
    }

    if (latestPlayback.value.mediaId && latestPlayback.value.mediaId !== mediaId) {
      await flushHistory()
    }

    if (!mounted || generation !== selectionGeneration) return

    lastRequestedSecond.value = 0
    trackedViewMediaId.value = ''
    completionTrackedMediaId.value = ''
    latestPlayback.value = {
      mediaId: '',
      progressSeconds: 0,
      durationSeconds: 0
    }
    await loadMedia(mediaId)
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  mounted = false
  selectionGeneration += 1
  flushHistory()
  watchStore.reset()
})

async function loadMedia(mediaId) {
  loadError.value = ''
  try {
    await watchStore.fetchMedia(mediaId)
  } catch (error) {
    if (mounted && route.params.id === mediaId) {
      loadError.value = error.response?.status === 404 ? '找不到这部影片' : '暂时无法读取影片'
    }
  }
}

async function submitComment(content) {
  const key = commentDraftKey.value
  const draft = watchStore.commentDrafts[key]
  const mediaId = route.params.id
  try {
    await watchStore.submitComment(mediaId, content)
    if (watchStore.commentDrafts[key] === draft) delete watchStore.commentDrafts[key]
  } catch (error) {
    if (!mounted || route.params.id !== mediaId) return
    if (error.response?.status === 401) goLogin()
    else toastStore.error(error.response?.data?.message || '评论发布失败，请重试')
  }
}

async function submitReply({ parentId, content, done }) {
  try {
    await watchStore.submitComment(route.params.id, content, parentId)
    done()
  } catch (error) {
    if (error.response?.status === 401) {
      goLogin()
      return
    }
    toastStore.error(error.response?.data?.message || '回复发布失败')
  }
}

function changeCommentSort(sort) {
  watchStore.setCommentSort(route.params.id, sort).catch(() => {})
}

async function toggleLike() {
  if (!authStore.isAuthenticated) {
    goLogin()
    return
  }
  try {
    await watchStore.toggleLike(route.params.id, !watchStore.detail.liked)
  } catch (error) {
    if (error.response?.status === 401) {
      goLogin()
    } else {
      toastStore.error('点赞失败，请稍后再试')
    }
  }
}

async function deleteComment(comment) {
  const shouldDelete = window.confirm('确定要删除这条评论吗？')
  if (!shouldDelete) {
    return
  }

  try {
    await watchStore.deleteComment(route.params.id, comment.id)
    if (profileStore.profile?.user?.id === comment.userId) {
      profileStore.fetchProfile().catch(() => {})
    }
  } catch (error) {
    if (error.response?.status === 401) {
      goLogin()
    } else {
      toastStore.error(error.response?.data?.message || '删除评论失败，请稍后再试')
    }
  }
}

async function toggleCommentLike(comment) {
  try {
    await watchStore.toggleCommentLike(route.params.id, comment.id, !comment.likedByMe)
  } catch (error) {
    if (error.response?.status === 401) {
      goLogin()
    } else {
      toastStore.error('评论点赞失败，请稍后再试')
    }
  }
}

async function toggleFavorite() {
  if (!authStore.isAuthenticated) {
    goLogin()
    return
  }

  try {
    await watchStore.toggleFavorite(route.params.id, !watchStore.detail.favorited)
    await profileStore.fetchFavorites().catch(() => {})
  } catch (error) {
    if (error.response?.status === 401) {
      goLogin()
    } else {
      toastStore.error('收藏操作失败，请稍后再试')
    }
  }
}

function promoteVip() {
  if (!authStore.isAuthenticated) {
    goLogin()
    return
  }
  router.push('/Flex/vip')
}

function goLogin() {
  router.push({
    name: 'login',
    query: {
      redirect: route.fullPath
    }
  })
}

function handlePlayStarted() {
  if (!watchStore.detail || watchStore.detail.locked) {
    return
  }

  const mediaId = watchStore.detail.media.id
  if (trackedViewMediaId.value === mediaId) {
    return
  }

  const generation = selectionGeneration
  watchStore.trackView(mediaId).then(result => {
    if (result && mounted && generation === selectionGeneration) trackedViewMediaId.value = mediaId
  }).catch(() => {})
}

function handleProgress(event) {
  if (!authStore.isAuthenticated || !watchStore.detail || watchStore.detail.locked) {
    return
  }

  const video = event.target
  if (!Number.isFinite(video?.duration) || video.duration <= 0 || !Number.isFinite(video.currentTime) || video.currentTime < 0) {
    return
  }

  const currentSecond = Math.floor(video.currentTime)
  const durationSeconds = Math.floor(video.duration)
  latestPlayback.value = {
    mediaId: watchStore.detail.media.id,
    progressSeconds: currentSecond,
    durationSeconds
  }

  const completionThreshold = Math.floor(durationSeconds * 0.9)
  const shouldTrackCompletion = video.ended || currentSecond >= completionThreshold
  if (shouldTrackCompletion && completionTrackedMediaId.value !== watchStore.detail.media.id) {
    const generation = selectionGeneration
    const mediaId = watchStore.detail.media.id
    watchStore.trackCompletion(mediaId).then(result => {
      if (result && mounted && generation === selectionGeneration) completionTrackedMediaId.value = mediaId
    }).catch(() => {})
  }

  const remainingSeconds = Math.max(0, durationSeconds - currentSecond)
  const shouldPersist = video.ended || video.paused || Math.abs(currentSecond - lastRequestedSecond.value) >= 5 || remainingSeconds <= 2

  if (!shouldPersist) {
    return
  }

  persistHistory(currentSecond, durationSeconds)
}

function persistHistory(progressSeconds, durationSeconds) {
  if (!watchStore.detail) return
  saveProgress(watchStore.detail.media.id, progressSeconds, durationSeconds).catch(() => {})
}

async function saveProgress(mediaId, progressSeconds, durationSeconds) {
  if (progressSeconds < 0 || progressSeconds === lastRequestedSecond.value) return
  const previous = lastRequestedSecond.value
  const generation = selectionGeneration
  lastRequestedSecond.value = progressSeconds
  try {
    await watchStore.saveHistory({ mediaId, progressSeconds, durationSeconds })
  } catch (error) {
    if (generation === selectionGeneration && lastRequestedSecond.value === progressSeconds) {
      lastRequestedSecond.value = previous
    }
    throw error
  }
}

async function flushHistory() {
  if (!authStore.isAuthenticated || !latestPlayback.value.mediaId) return
  const { mediaId, progressSeconds, durationSeconds } = latestPlayback.value
  try {
    await saveProgress(mediaId, progressSeconds, durationSeconds)
  } catch (error) {
    // The next playback event can retry failed history writes.
  }
}

</script>

<style scoped src="../components/watch/screening-page.css"></style>
