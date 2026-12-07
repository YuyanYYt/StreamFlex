<template>
  <Transition
    :css="false"
    mode="out-in"
    @before-enter="beforeLayoutEnter"
    @enter="enterLayout"
    @leave="leaveLayout"
    @after-enter="afterLayoutEnter"
    @enter-cancelled="afterLayoutEnter"
  >
    <AppShell v-if="layout === 'app'" key="app">
      <AnimatedRouterView scope="app" />
    </AppShell>
    <AdminShell v-else-if="layout === 'admin'" key="admin">
      <AnimatedRouterView scope="admin-shell" />
    </AdminShell>
    <div v-else key="auth" class="auth-route-shell">
      <AnimatedRouterView scope="auth" />
    </div>
  </Transition>
  <ToastViewport />
  <FloatingAiAssistant v-if="layout === 'app'" :key="assistantSession" />
</template>

<script setup>
import { animate, remove } from 'animejs'
import { computed, watchEffect } from 'vue'
import { useRoute } from 'vue-router'
import FloatingAiAssistant from '@/components/assistant/FloatingAiAssistant.vue'
import { useAuthStore } from '@/stores/auth'
import AdminShell from '@/components/layout/AdminShell.vue'
import AppShell from '@/components/layout/AppShell.vue'
import AnimatedRouterView from '@/components/shared/AnimatedRouterView.vue'
import ToastViewport from '@/components/shared/ToastViewport.vue'

const route = useRoute()
const auth = useAuthStore()
const assistantSession = computed(() => JSON.stringify([auth.user?.id || 'guest', auth.isVip]))
const usesFixedStage = computed(() => route.name === 'home' || route.name === 'optical-lab')

const layout = computed(() => {
  if (route.meta.layout === 'admin') {
    return 'admin'
  }

  if (route.meta.layout === 'auth') {
    return 'auth'
  }

  return 'app'
})

watchEffect(() => {
  const suffix = route.meta.title ? ` - ${route.meta.title}` : ''
  document.title = `StreamFlex${suffix}`
})

function beforeLayoutEnter(element) {
  if (shouldReduceMotion()) {
    element.style.opacity = '1'
    element.style.transform = ''
    return
  }

  remove(element)
  element.style.opacity = '0'
  element.style.transform = usesFixedStage.value ? '' : 'translate3d(0, 10px, 0) scale(0.996)'
}

function enterLayout(element, done) {
  if (shouldReduceMotion()) {
    done()
    return
  }

  const options = usesFixedStage.value
    ? { opacity: 1, duration: 300, ease: 'outCubic', onComplete: done }
    : { opacity: 1, y: 0, scale: 1, duration: 360, ease: 'outExpo', onComplete: done }
  animate(element, options)
}

function leaveLayout(element, done) {
  if (shouldReduceMotion()) {
    done()
    return
  }

  remove(element)
  const options = usesFixedStage.value
    ? { opacity: 0, duration: 180, ease: 'inCubic', onComplete: done }
    : { opacity: 0, y: -8, scale: 0.998, duration: 180, ease: 'inCubic', onComplete: done }
  animate(element, options)
}

function afterLayoutEnter(element) {
  element.style.opacity = ''
  element.style.transform = ''
}

function shouldReduceMotion() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}
</script>
