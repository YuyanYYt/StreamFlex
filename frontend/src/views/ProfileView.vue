<template>
  <NotesDirectory v-if="profileStore.profile" label="个人档案 / Account" title="Member Dossier.">
    <template #sidebar>
      <ProfileSidebar
        :user="profileStore.profile.user"
        :active-tab="activeTab"
        @select="setTab"
        @logout="logout"
      />
    </template>
    <div class="profile-layout__content">
        <ProfileOverviewPanel
          v-if="activeTab === 'overview'"
          :profile="profileStore.profile"
          :history="profileStore.history"
        />
        <ProfileEditPanel
          v-else-if="activeTab === 'edit'"
          :profile="profileStore.profile"
          :saving="profileStore.savingProfile"
          :error="profileStore.saveError"
          @save="saveProfile"
        />
        <FavoritesPanel v-else :favorites="profileStore.favorites" />
    </div>
  </NotesDirectory>
  <div v-else-if="loadError" class="empty-state profile-load-error" role="alert">
    <h3>{{ loadError }}</h3>
    <div class="profile-load-error__actions"><button class="primary-button" type="button" @click="loadAll">重试</button></div>
  </div>
  <div v-else class="page-status">正在同步你的个人数据...</div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ProfileEditPanel from '@/components/profile/ProfileEditPanel.vue'
import NotesDirectory from '@/components/profile/NotesDirectory.vue'
import FavoritesPanel from '@/components/profile/FavoritesPanel.vue'
import ProfileOverviewPanel from '@/components/profile/ProfileOverviewPanel.vue'
import ProfileSidebar from '@/components/profile/ProfileSidebar.vue'
import {
  REALTIME_EVENTS,
  debounceRefresh,
  matchesUser,
  useRealtimeRefresh
} from '@/composables/useRealtimeRefresh'
import { useAuthStore } from '@/stores/auth'
import { useProfileStore } from '@/stores/profile'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const profileStore = useProfileStore()
const loadError = ref('')
const activeTab = computed(() => {
  if (route.query.tab === 'favorites') {
    return 'favorites'
  }
  if (route.query.tab === 'edit') {
    return 'edit'
  }
  return 'overview'
})

async function loadAll() {
  try {
    loadError.value = ''
    await profileStore.fetchProfile()
    await Promise.all([profileStore.fetchFavorites(), profileStore.fetchHistory()])
  } catch (error) {
    loadError.value = '个人数据暂时无法同步'
  }
}

onMounted(loadAll)

const refreshProfile = debounceRefresh(() => {
  if (route.name !== 'profile' || !authStore.isAuthenticated) return
  profileStore.fetchProfile().catch(() => {})
  if (activeTab.value === 'favorites') {
    profileStore.fetchFavorites().catch(() => {})
  }
  if (activeTab.value === 'overview') {
    profileStore.fetchHistory().catch(() => {})
  }
})

useRealtimeRefresh((event) => {
  if (!matchesUser(event, authStore.user?.id)) {
    return
  }

  if ([REALTIME_EVENTS.USER_CHANGED, REALTIME_EVENTS.FAVORITES_CHANGED, REALTIME_EVENTS.HISTORY_CHANGED].includes(event.type)) {
    refreshProfile()
  }
})

watch(
  () => route.query.tab,
  async (tab) => {
    if (route.name !== 'profile' || !authStore.isAuthenticated) return
    try {
      if (tab === 'favorites') {
        await profileStore.fetchFavorites()
        return
      }

      await profileStore.fetchHistory()
    } catch {
      // keep existing cached tab state if background sync fails
    }
  }
)

function setTab(tab) {
  router.push({
    path: '/Flex/profile',
    query: tab === 'overview' ? {} : { tab }
  })
}

async function saveProfile(payload) {
  try {
    await profileStore.updateProfile(payload)
    router.push('/Flex/profile')
  } catch (error) {
    // The form already displays a readable error message.
  }
}

function logout() {
  profileStore.reset()
  authStore.logout()
  router.push('/Flex')
}
</script>

<style scoped>
.profile-layout__content { min-width: 0; }
.profile-layout__content :deep(.content-card) { min-height: auto; padding: 0; background: transparent; border: none; box-shadow: none; border-radius: 0; backdrop-filter: none; }
.profile-layout__content :deep(.profile-overview) { gap: clamp(30px,4vw,56px); }
.profile-load-error { max-width: 1380px; width: calc(100% - 2 * var(--folio-gutter)); margin: calc(var(--header-height) + 2.75rem) auto 4rem; }
.profile-load-error__actions { margin-top: 14px; }
</style>
