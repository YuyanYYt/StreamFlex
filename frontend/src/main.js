import { createApp } from 'vue'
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
realtimeStore.connect()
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
  authStore.handleUnauthorized(event.detail?.audience)
})

app.mount('#app')
