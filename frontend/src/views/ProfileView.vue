<template>
  <div class="profile-layout" v-if="profileStore.profile">
    <ProfileSidebar
      :user="profileStore.profile.user"
      :active-tab="activeTab"
      @select="setTab"
      @logout="logout"
    />

    <div class="profile-layout__content">
      <ProfileOverviewPanel
        v-if="activeTab === 'overview'"
        :profile="profileStore.profile"
        :history="profileStore.history"
        :saving="profileStore.savingProfile"
        :error="profileStore.saveError"
        @save="saveProfile"
      />
      <FavoritesPanel v-else :favorites="profileStore.favorites" />
    </div>
  </div>
  <div v-else class="page-status">正在同步你的个人数据...</div>
</template>

<script setup>
import { computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import FavoritesPanel from '@/components/profile/FavoritesPanel.vue'
import ProfileOverviewPanel from '@/components/profile/ProfileOverviewPanel.vue'
import ProfileSidebar from '@/components/profile/ProfileSidebar.vue'
import { useAuthStore } from '@/stores/auth'
import { useProfileStore } from '@/stores/profile'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const profileStore = useProfileStore()
const activeTab = computed(() => (route.query.tab === 'favorites' ? 'favorites' : 'overview'))

onMounted(async () => {
  await profileStore.fetchProfile()
  await Promise.all([profileStore.fetchFavorites(), profileStore.fetchHistory()])
})

watch(
  () => route.query.tab,
  async (tab) => {
    if (tab === 'favorites') {
      await profileStore.fetchFavorites()
      return
    }

    await profileStore.fetchHistory()
  }
)

function setTab(tab) {
  router.push({
    path: '/Flex/profile',
    query: tab === 'favorites' ? { tab } : {}
  })
}

async function saveProfile(payload) {
  try {
    await profileStore.updateProfile(payload)
  } catch (error) {
    // The form already displays a readable error message.
  }
}

function logout() {
  authStore.logout()
  router.push('/Flex')
}
</script>
