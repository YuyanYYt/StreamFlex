<template>
  <div class="page-stack">
    <div v-if="watchStore.loading" class="page-status">正在加载视频详情...</div>
    <template v-else-if="watchStore.detail">
      <VideoPlayerPanel
        :detail="watchStore.detail"
        @toggle-favorite="toggleFavorite"
        @promote-vip="promoteVip"
        @progress="handleProgress"
        @play-started="handlePlayStarted"
      />

      <section class="content-card">
        <SectionHeader
          title="评论区"
          :description="`当前共有 ${watchStore.detail.commentsCount} 条评论`"
        />
        <CommentComposer
          :is-authenticated="authStore.isAuthenticated"
          :loading="watchStore.submittingComment"
          @submit="submitComment"
          @login="goLogin"
        />
        <CommentList
          :comments="watchStore.comments"
          :is-authenticated="authStore.isAuthenticated"
          :liking-ids="watchStore.likingCommentIds"
          :deleting-ids="watchStore.deletingCommentIds"
          @toggle-like="toggleCommentLike"
          @delete="deleteComment"
          @login="goLogin"
        />
      </section>

      <section class="content-card">
        <SectionHeader title="相关推荐" description="继续留在这个世界观里看看。" />
        <MediaGrid :items="watchStore.detail.recommendations" />
      </section>
    </template>
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import CommentComposer from '@/components/watch/CommentComposer.vue'
import CommentList from '@/components/watch/CommentList.vue'
import VideoPlayerPanel from '@/components/watch/VideoPlayerPanel.vue'
import MediaGrid from '@/components/shared/MediaGrid.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import {
  REALTIME_EVENTS,
  debounceRefresh,
  matchesMedia,
  useRealtimeRefresh
} from '@/composables/useRealtimeRefresh'
import { useAuthStore } from '@/stores/auth'
import { useProfileStore } from '@/stores/profile'
import { useWatchStore } from '@/stores/watch'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const watchStore = useWatchStore()
const profileStore = useProfileStore()
const lastSavedSecond = ref(0)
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
})

watch(
  () => route.params.id,
  async (mediaId) => {
    if (!mediaId) {
      return
    }

    if (latestPlayback.value.mediaId && latestPlayback.value.mediaId !== mediaId) {
      await flushHistory()
    }

    lastSavedSecond.value = 0
    trackedViewMediaId.value = ''
    completionTrackedMediaId.value = ''
    latestPlayback.value = {
      mediaId: '',
      progressSeconds: 0,
      durationSeconds: 0
    }
    await watchStore.fetchMedia(mediaId)
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  flushHistory()
  watchStore.reset()
})

async function submitComment(content) {
  try {
    await watchStore.submitComment(route.params.id, content)
  } catch (error) {
    goLogin()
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
    }
  }
}

async function toggleCommentLike(comment) {
  try {
    await watchStore.toggleCommentLike(route.params.id, comment.id, !comment.likedByMe)
  } catch (error) {
    if (error.response?.status === 401) {
      goLogin()
    }
  }
}

async function toggleFavorite() {
  if (!authStore.isAuthenticated) {
    goLogin()
    return
  }

  await watchStore.toggleFavorite(route.params.id, !watchStore.detail.favorited)
  await profileStore.fetchFavorites().catch(() => {})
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

  trackedViewMediaId.value = mediaId
  watchStore.trackView(mediaId).catch(() => {
    trackedViewMediaId.value = ''
  })
}

function handleProgress(event) {
  if (!authStore.isAuthenticated || !watchStore.detail || watchStore.detail.locked) {
    return
  }

  const video = event.target
  if (!video?.duration || Number.isNaN(video.duration)) {
    return
  }

  const currentSecond = Math.floor(video.currentTime)
  const durationSeconds = Math.floor(video.duration)
  latestPlayback.value = {
    mediaId: watchStore.detail.media.id,
    progressSeconds: currentSecond,
    durationSeconds
  }

  if (currentSecond <= 0) {
    return
  }

  const completionThreshold = Math.floor(durationSeconds * 0.9)
  const shouldTrackCompletion = video.ended || currentSecond >= completionThreshold
  if (shouldTrackCompletion && completionTrackedMediaId.value !== watchStore.detail.media.id) {
    completionTrackedMediaId.value = watchStore.detail.media.id
    watchStore.trackCompletion(watchStore.detail.media.id).catch(() => {
      completionTrackedMediaId.value = ''
    })
  }

  const remainingSeconds = Math.max(0, durationSeconds - currentSecond)
  const shouldPersist = video.ended || video.paused || currentSecond - lastSavedSecond.value >= 5 || remainingSeconds <= 2

  if (!shouldPersist) {
    return
  }

  persistHistory(currentSecond, durationSeconds)
}

function persistHistory(progressSeconds, durationSeconds) {
  if (!watchStore.detail || watchStore.savingHistory || progressSeconds <= lastSavedSecond.value) {
    return
  }

  watchStore.saveHistory({
    mediaId: watchStore.detail.media.id,
    progressSeconds,
    durationSeconds
  }).then(() => {
    lastSavedSecond.value = progressSeconds
  }).catch(() => {})
}

async function flushHistory() {
  if (!authStore.isAuthenticated || !latestPlayback.value.mediaId) {
    return
  }

  const { mediaId, progressSeconds, durationSeconds } = latestPlayback.value
  if (progressSeconds <= 0 || progressSeconds <= lastSavedSecond.value) {
    return
  }

  try {
    await watchStore.saveHistory({
      mediaId,
      progressSeconds,
      durationSeconds
    })
    lastSavedSecond.value = progressSeconds
  } catch (error) {
    // Ignore flush failures and let the next playback event retry.
  }
}
</script>
