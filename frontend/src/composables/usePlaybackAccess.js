import { ref, watch } from 'vue'

export function usePlaybackAccess(source, requestAccess, startDelay = 0) {
  const url = ref('')
  const error = ref('')
  const loading = ref(false)
  let retry = () => {}
  let reportError = () => {}

  watch(source, (key, _previous, onCleanup) => {
    let timer
    let controller
    let active = true
    let retryDelay = 5000
    url.value = ''
    error.value = ''
    loading.value = Boolean(key)

    function clearPending() {
      clearTimeout(timer)
      controller?.abort()
    }

    function showError(message) {
      clearPending()
      url.value = ''
      error.value = message
      loading.value = false
    }

    async function refresh() {
      clearPending()
      const request = new AbortController()
      controller = request
      error.value = ''
      loading.value = !url.value

      try {
        const { data } = await requestAccess(key, request.signal)
        if (!active || request.signal.aborted) return
        url.value = data.url
        retryDelay = 5000
        if (data.expiresInSeconds > 0) {
          // Renew the stream cookie without changing a playing video's src.
          timer = setTimeout(refresh, Math.max(1, data.expiresInSeconds - 30) * 1000)
        }
      } catch (failure) {
        if (!active || request.signal.aborted) return
        const status = failure.response?.status
        if (url.value && (!status || status === 408 || status === 429 || status >= 500)) {
          // A failed renewal can leave already buffered media and the existing cookie usable.
          timer = setTimeout(refresh, retryDelay)
          retryDelay = Math.min(30000, retryDelay * 2)
        } else {
          showError(failure.response?.data?.message || '暂时无法取得播放权限')
        }
      } finally {
        if (active && controller === request) loading.value = false
      }
    }

    retry = () => { if (key) refresh() }
    reportError = () => showError('视频加载失败，可以重试')
    onCleanup(() => {
      active = false
      clearPending()
    })

    if (key) {
      if (startDelay > 0) timer = setTimeout(refresh, startDelay)
      else refresh()
    }
  }, { immediate: true })

  return { url, error, loading, retry: () => retry(), reportError: () => reportError() }
}
