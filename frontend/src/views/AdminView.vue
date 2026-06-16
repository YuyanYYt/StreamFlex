<template>
  <div v-if="checkingAccess" class="page-status">正在验证管理员身份...</div>
  <div v-else class="page-stack admin-workspace">
    <section class="content-card admin-workspace__intro">
      <div>
        <p class="eyebrow">运营工作台</p>
        <h2>{{ activeConfig.workspaceTitle }}</h2>
        <p>{{ activeConfig.workspaceDescription }}</p>
      </div>
      <div class="admin-workspace__intro-actions">
        <button
          v-for="item in quickActions"
          :key="item.routeName"
          class="ghost-button"
          type="button"
          @click="goSection(item.routeName)"
        >
          {{ item.label }}
        </button>
      </div>
    </section>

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

const activeConfig = computed(() => ({
  workspaceTitle: route.meta.workspaceTitle || '运营后台',
  workspaceDescription: route.meta.workspaceDescription || '管理视频、上传素材并查看运营数据。'
}))

onMounted(async () => {
  await authStore.initialize()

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
