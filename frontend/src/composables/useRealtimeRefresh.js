import { getCurrentScope, onBeforeUnmount, onScopeDispose } from 'vue'
import { useRealtimeStore } from '@/stores/realtime'

export const REALTIME_EVENTS = {
  MEDIA_CHANGED: 'MEDIA_CHANGED',
  MEDIA_METRICS_CHANGED: 'MEDIA_METRICS_CHANGED',
  COMMENTS_CHANGED: 'COMMENTS_CHANGED',
  USER_CHANGED: 'USER_CHANGED',
  FAVORITES_CHANGED: 'FAVORITES_CHANGED',
  HISTORY_CHANGED: 'HISTORY_CHANGED',
  KNOWLEDGE_CHANGED: 'KNOWLEDGE_CHANGED'
}

const MEDIA_REFRESH_EVENTS = new Set([
  REALTIME_EVENTS.MEDIA_CHANGED,
  REALTIME_EVENTS.MEDIA_METRICS_CHANGED,
  REALTIME_EVENTS.COMMENTS_CHANGED,
  REALTIME_EVENTS.FAVORITES_CHANGED
])

export function useRealtimeRefresh(handler) {
  const realtimeStore = useRealtimeStore()
  const unsubscribe = realtimeStore.subscribe(handler)
  onBeforeUnmount(unsubscribe)
  return realtimeStore
}

export function isMediaRefreshEvent(event) {
  return MEDIA_REFRESH_EVENTS.has(event.type)
}

export function matchesMedia(event, mediaId) {
  const eventMediaId = event.payload?.mediaId
  return !eventMediaId || eventMediaId === mediaId
}

export function matchesUser(event, userId) {
  const eventUserId = event.payload?.userId
  return !eventUserId || eventUserId === userId
}

export function debounceRefresh(callback, delay = 180) {
  let timer
  if (getCurrentScope()) {
    onScopeDispose(() => clearTimeout(timer))
  }
  return (...args) => {
    clearTimeout(timer)
    timer = setTimeout(() => {
      callback(...args)
    }, delay)
  }
}
