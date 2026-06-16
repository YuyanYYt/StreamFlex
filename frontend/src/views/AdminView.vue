<template>
  <div v-if="checkingAccess" class="page-status">正在验证管理员身份...</div>
  <div v-else class="page-stack admin-workspace">
    <section class="content-card admin-workspace__intro">
      <div>
        <p class="eyebrow">运营工作台</p>
        <h2>{{ activeConfig.title }}</h2>
        <p>{{ activeConfig.description }}</p>
      </div>
      <div class="admin-workspace__intro-actions">
        <button
          v-for="item in quickActions"
          :key="item.tab"
          class="ghost-button"
          type="button"
          @click="setTab(item.tab)"
        >
          {{ item.label }}
        </button>
      </div>
    </section>

    <AdminDashboardPanel v-if="activeTab === 'dashboard'" />
    <AdminMediaPanel v-else-if="activeTab === 'media'" />
    <AdminUploadsPanel v-else-if="activeTab === 'uploads'" />
    <AdminAnalyticsPanel v-else-if="activeTab === 'analytics'" />
    <AdminUsersPanel v-else-if="activeTab === 'users'" />
    <AdminCommentsPanel v-else />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdminAnalyticsPanel from '@/components/admin/AdminAnalyticsPanel.vue'
import AdminCommentsPanel from '@/components/admin/AdminCommentsPanel.vue'
import AdminDashboardPanel from '@/components/admin/AdminDashboardPanel.vue'
import AdminMediaPanel from '@/components/admin/AdminMediaPanel.vue'
import AdminUploadsPanel from '@/components/admin/AdminUploadsPanel.vue'
import AdminUsersPanel from '@/components/admin/AdminUsersPanel.vue'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const toastStore = useToastStore()
const checkingAccess = ref(true)

const tabConfig = {
  dashboard: {
    title: '核心指标与站内趋势',
    description: '先看全站播放、完播、活跃用户和最近更新，快速判断今天的运营状态。'
  },
  media: {
    title: '视频库管理',
    description: '统一维护视频标题、分类、状态、排序权重和发布时间，不再进入用户观看页。'
  },
  uploads: {
    title: '上传中心',
    description: '集中上传封面和视频，读取文件元数据并创建草稿或直接发布。'
  },
  analytics: {
    title: '单视频与全局分析',
    description: '聚焦播放量、完播率、收藏、评论和最近播放时间，帮助判断内容表现。'
  },
  users: {
    title: '用户管理',
    description: '管理会员状态、停用状态和活跃用户，支持运营侧快速干预。'
  },
  comments: {
    title: '评论管理',
    description: '筛选、隐藏、恢复或删除评论，保持讨论区健康。'
  }
}

const quickActions = [
  { tab: 'uploads', label: '上传新视频' },
  { tab: 'analytics', label: '查看数据' },
  { tab: 'media', label: '管理视频库' }
]

const activeTab = computed(() => {
  const tab = route.query.tab?.toString() || 'dashboard'
  return tabConfig[tab] ? tab : 'dashboard'
})

const activeConfig = computed(() => tabConfig[activeTab.value])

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

function setTab(tab) {
  router.replace({
    path: '/Flex/admin',
    query: tab === 'dashboard' ? {} : { tab }
  })
}
</script>
