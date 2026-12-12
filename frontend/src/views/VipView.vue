<template>
  <div v-if="vipData" class="vip-index">
    <VipHero :response="vipData" :loading="profileStore.activatingVip" @action="handleAction" />
    <div class="section-boundary" aria-hidden="true">
      <canvas class="boundary-canvas" data-from="#16171A" data-to="#F3F1EC"></canvas>
    </div>
    <KineticMarquee
      theme="paper"
      :items="['STREAMFLEX PRO', '4K HDR MASTERING', 'EXCLUSIVE SCREENINGS', 'MULTIMODAL AI EVIDENCE', 'ZERO INTERRUPTIONS']"
    />

    <div class="vip-collections">
      <section
        v-for="section in vipData.sections"
        :key="section.id"
        class="vip-collection"
      >
        <SectionHeader :title="section.title" :description="section.description" />
        <MediaGrid :items="section.items" />
      </section>
    </div>

    <div class="section-boundary" aria-hidden="true">
      <canvas class="boundary-canvas" data-from="#F3F1EC" data-to="#16171A"></canvas>
    </div>
  </div>
  <div v-else-if="loadError" class="empty-state vip-error" role="alert">
    <h3>{{ loadError }}</h3>
    <div class="vip-error__actions">
      <button class="primary-button" type="button" @click="fetchVip">重新加载</button>
    </div>
  </div>
  <div v-else class="page-status">正在准备会员内容...</div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import http from '@/api/http'
import MediaGrid from '@/components/shared/MediaGrid.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import KineticMarquee from '@/components/motion/KineticMarquee.vue'
import VipHero from '@/components/vip/VipHero.vue'
import {
  REALTIME_EVENTS,
  debounceRefresh,
  isMediaRefreshEvent,
  matchesUser,
  useRealtimeRefresh
} from '@/composables/useRealtimeRefresh'
import { useAuthStore } from '@/stores/auth'
import { useProfileStore } from '@/stores/profile'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const profileStore = useProfileStore()
const vipData = ref(null)
const loadError = ref('')

async function fetchVip() {
  try {
    loadError.value = ''
    const { data } = await http.get('/vip')
    vipData.value = data
  } catch (error) {
    loadError.value = '会员专区暂时无法加载'
  }
}

onMounted(fetchVip)
watch(() => authStore.user?.vipActive, fetchVip)

const refreshVip = debounceRefresh(fetchVip)
useRealtimeRefresh((event) => {
  if (isMediaRefreshEvent(event)) {
    refreshVip()
    return
  }

  if (event.type === REALTIME_EVENTS.USER_CHANGED && matchesUser(event, authStore.user?.id)) {
    authStore.fetchMe().catch(() => {})
    refreshVip()
  }
})

async function handleAction() {
  if (!authStore.isVip && vipData.value?.checkoutAvailable !== true) return
  if (!authStore.isAuthenticated) {
    router.push({
      name: 'login',
      query: {
        redirect: route.fullPath
      }
    })
    return
  }

  if (!authStore.isVip) {
    try {
      await profileStore.activateVip()
    } catch {
      // profileStore.activateVip already displays toast feedback
    }
    return
  }

  router.push('/Flex/movies')
}
</script>

<style scoped>
.vip-index { background: var(--paper); }
.vip-collections { padding: clamp(42px, 5vw, 84px) 0 clamp(64px, 8vw, 120px); display: grid; gap: clamp(44px, 5.5vw, 80px); }
.vip-collection { width: min(100%, calc(1380px + 2 * var(--folio-gutter))); margin: 0 auto; padding: 0 var(--folio-gutter); }
.vip-error { max-width: 1380px; width: calc(100% - 2 * var(--folio-gutter)); margin: calc(var(--header-height) + 2.75rem) auto 4rem; }
.vip-error__actions { margin-top: 14px; }
</style>
