<template>
  <div class="admin-shell">
    <aside class="admin-shell__sidebar">
      <div class="admin-shell__brand">
        <RouterLink :to="{ name: 'admin-dashboard' }" class="brand-link brand-link--light">
          <span class="brand-link__icon">
            <i class="fa-solid fa-play"></i>
          </span>
          <span class="brand-link__name">StreamFlex Studio</span>
        </RouterLink>
        <p>内容运营后台</p>
      </div>

      <nav class="admin-shell__nav">
        <RouterLink
          v-for="item in navItems"
          :key="item.value"
          :to="{ name: item.routeName }"
          class="admin-shell__nav-link"
          :class="{ 'admin-shell__nav-link--active': activeTab === item.value }"
        >
          <i :class="item.icon"></i>
          <span>{{ item.label }}</span>
          <small>{{ item.note }}</small>
        </RouterLink>
      </nav>

      <div class="admin-shell__footer">
        <div class="admin-shell__identity">
          <strong>{{ authStore.user?.nickname || '管理员' }}</strong>
          <span>{{ authStore.user?.email || 'admin@streamflex.dev' }}</span>
        </div>
        <div class="admin-shell__actions">
          <RouterLink to="/Flex" class="ghost-button ghost-button--light">返回前台</RouterLink>
          <button class="ghost-button ghost-button--light" type="button" @click="logout">退出后台</button>
        </div>
      </div>
    </aside>

    <div class="admin-shell__content">
      <header class="admin-shell__header">
        <div>
          <p class="admin-shell__eyebrow">管理员工作台</p>
          <h1>{{ activeNav?.label || '运营后台' }}</h1>
          <p>{{ activeNav?.note || '管理视频、上传素材并查看运营数据。' }}</p>
        </div>
      </header>

      <main class="admin-shell__main">
        <slot />
      </main>

      <ToastViewport />
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import ToastViewport from '@/components/shared/ToastViewport.vue'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const navItems = [
  { value: 'dashboard', routeName: 'admin-dashboard', label: '仪表盘', note: '查看核心指标和站内趋势。', icon: 'fa-solid fa-chart-line' },
  { value: 'media', routeName: 'admin-media', label: '视频库', note: '维护视频资料、状态与排序。', icon: 'fa-solid fa-film' },
  { value: 'uploads', routeName: 'admin-uploads', label: '上传中心', note: '上传封面和视频并创建草稿。', icon: 'fa-solid fa-cloud-arrow-up' },
  { value: 'analytics', routeName: 'admin-analytics', label: '数据分析', note: '查看播放、完播和互动表现。', icon: 'fa-solid fa-wave-square' },
  { value: 'users', routeName: 'admin-users', label: '用户管理', note: '管理会员、停用状态和活跃用户。', icon: 'fa-solid fa-users' },
  { value: 'comments', routeName: 'admin-comments', label: '评论管理', note: '审核评论并处理异常内容。', icon: 'fa-regular fa-comments' }
]

const activeTab = computed(() => route.meta.adminSection || 'dashboard')
const activeNav = computed(() => navItems.find((item) => item.value === activeTab.value))

function logout() {
  authStore.logout()
  router.push('/Flex/admin/login')
}
</script>
