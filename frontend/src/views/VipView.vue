<template>
  <div v-if="vipData" class="vip-index">
    <VipHero :response="vipData" :loading="profileStore.activatingVip" @action="handleAction" />

    <section
      v-for="section in vipData.sections"
      :key="section.id"
      class="vip-collection"
    >
      <SectionHeader :title="section.title" :description="section.description" />
      <MediaGrid :items="section.items" />
    </section>
  </div>
  <div v-else class="page-status">正在准备会员内容...</div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import http from '@/api/http'
import MediaGrid from '@/components/shared/MediaGrid.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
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

async function fetchVip() {
  const { data } = await http.get('/vip')
  vipData.value = data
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
    await profileStore.activateVip()
    await authStore.fetchMe()
    await fetchVip()
    return
  }

  router.push('/Flex/movies')
}
</script>

<style scoped>
.vip-index { padding-bottom: clamp(64px, 8vw, 130px); }
.vip-collection { max-width: 1500px; margin: clamp(42px, 5vw, 80px) auto 0; padding: 0 var(--folio-gutter); }
</style>
