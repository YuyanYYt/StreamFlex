import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { useAuthStore } from '@/stores/auth'
import { resolveAuthAudience } from '@/utils/auth-session'
import './styles.css'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)
app.use(router)

const authStore = useAuthStore(pinia)
authStore.initialize(resolveAuthAudience(window.location.pathname))

router.afterEach((to) => {
  authStore.initialize(resolveAuthAudience(to.path))
})

window.addEventListener('streamflex:unauthorized', (event) => {
  authStore.handleUnauthorized(event.detail?.audience)
})

app.mount('#app')
