<template>
  <div v-if="vipData" class="page-stack">
    <VipHero :response="vipData" :loading="profileStore.activatingVip" @action="handleAction" />

    <section
      v-for="section in vipData.sections"
      :key="section.id"
      class="content-card"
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
