<template>
  <div v-if="checkingAccess" class="page-status">正在验证管理员身份...</div>
  <div v-else class="page-stack admin-workspace">
    <header class="studio-topbar">
      <p>
        <span lang="en">Studio</span> / <span lang="en">{{ sectionLabel }}</span>
        <strong v-if="route.meta.workspaceTitle" class="studio-topbar__title">· {{ route.meta.workspaceTitle }}</strong>
      </p>
      <div class="admin-workspace__intro-actions">
        <button
          v-for="item in quickActions"
          :key="item.routeName"
          class="ghost-button"
          :class="{ 'is-current': route.name === item.routeName }"
          type="button"
          :aria-current="route.name === item.routeName ? 'page' : undefined"
          @click="goSection(item.routeName)"
        >
          {{ item.label }}
        </button>
      </div>
    </header>

    <AnimatedRouterView scope="admin-page" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AnimatedRouterView from '@/components/shared/AnimatedRouterView.vue'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const toastStore = useToastStore()
const checkingAccess = ref(true)

const quickActions = [
  { routeName: 'admin-uploads', label: '上传新视频' },
  { routeName: 'admin-analytics', label: '查看数据' },
  { routeName: 'admin-media', label: '管理视频库' }
]
const sectionLabels = {
  dashboard: 'Overview',
  media: 'Library',
  uploads: 'Uploads',
  analytics: 'Analytics',
  users: 'Users',
  comments: 'Comments'
}
const sectionLabel = computed(() => sectionLabels[route.meta.adminSection] || route.meta.adminSection)

onMounted(async () => {
  await authStore.initialize('admin')

  if (!authStore.isAuthenticated) {
    router.replace({
      name: 'admin-login',
      query: {
        redirect: route.fullPath
      }
    })
    return
  }

  if (!authStore.isAdmin) {
    toastStore.error('请使用管理员账号登录后台')
    router.replace({
      name: 'admin-login',
      query: {
        redirect: route.fullPath
      }
    })
    return
  }

  checkingAccess.value = false
})

function goSection(routeName) {
  router.push({ name: routeName })
}
</script>
