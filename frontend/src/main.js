import { createApp, watch } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { useAuthStore } from '@/stores/auth'
import { useRealtimeStore } from '@/stores/realtime'
import { resolveAuthAudience } from '@/utils/auth-session'
import './styles.css'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)
app.use(router)

const authStore = useAuthStore(pinia)
const realtimeStore = useRealtimeStore(pinia)
authStore.initialize(resolveAuthAudience(window.location.pathname))
watch(() => [authStore.audience, authStore.token], () => {
  realtimeStore.disconnect()
  realtimeStore.connect()
}, { immediate: true, flush: 'sync' })
realtimeStore.subscribe((event) => {
  if (event.type !== 'USER_CHANGED') {
    return
  }

  const userId = event.payload?.userId
  if (!authStore.user?.id || (userId && userId !== authStore.user.id)) {
    return
  }

  authStore.fetchMe().catch(() => {
    authStore.initialize(resolveAuthAudience(router.currentRoute.value.path))
  })
})

router.afterEach((to) => {
  authStore.initialize(resolveAuthAudience(to.path))
})

window.addEventListener('streamflex:unauthorized', (event) => {
  const audience = event.detail?.audience
  authStore.handleUnauthorized(audience)
  const current = router.currentRoute.value
  const currentAudience = resolveAuthAudience(current.path)
  if (audience && audience !== currentAudience) {
    return
  }
  if (current.meta.requiresAdmin && current.name !== 'admin-login') {
    router.replace({ name: 'admin-login', query: { redirect: current.fullPath } })
  } else if (current.meta.requiresAuth && !current.meta.requiresAdmin && current.name !== 'login') {
    router.replace({ name: 'login', query: { redirect: current.fullPath } })
  }
})

app.mount('#app')
