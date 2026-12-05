<template>
  <div class="admin-shell studio-shell">
    <aside class="studio-rail">
      <RouterLink :to="{ name: 'admin-dashboard' }" class="studio-brand" aria-label="StreamFlex 运营后台首页">
        <span aria-hidden="true">&gt;</span> StreamFlex<i aria-hidden="true"></i>
      </RouterLink>

      <nav class="studio-nav" aria-label="管理端导航">
        <RouterLink
          v-for="item in navItems"
          :key="item.value"
          :to="{ name: item.routeName }"
          class="studio-nav__link"
          :class="{ 'is-active': activeTab === item.value }"
          :aria-current="activeTab === item.value ? 'page' : undefined"
        >
          <span>{{ item.label }}</span>
          <small lang="en">{{ item.short }}</small>
        </RouterLink>
      </nav>

      <div class="studio-account">
        <strong>{{ authStore.user?.nickname || '管理员' }}</strong>
        <span>{{ authStore.user?.email }}</span>
        <div>
          <RouterLink to="/Flex">返回前台 ↗</RouterLink>
          <button type="button" @click="logout">退出登录</button>
        </div>
      </div>
    </aside>

    <main class="studio-main">
      <slot />
    </main>
    <ToastViewport />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import ToastViewport from '@/components/shared/ToastViewport.vue'
import { useAuthStore } from '@/stores/auth'
import '@/components/admin/studio.css'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const navItems = [
  { value: 'dashboard', routeName: 'admin-dashboard', label: '仪表盘', short: 'Overview' },
  { value: 'media', routeName: 'admin-media', label: '视频库', short: 'Library' },
  { value: 'uploads', routeName: 'admin-uploads', label: '上传中心', short: 'Upload' },
  { value: 'analytics', routeName: 'admin-analytics', label: '数据分析', short: 'Analytics' },
  { value: 'users', routeName: 'admin-users', label: '用户管理', short: 'Users' },
  { value: 'comments', routeName: 'admin-comments', label: '评论管理', short: 'Comments' }
]
const activeTab = computed(() => route.meta.adminSection || 'dashboard')

function logout() {
  authStore.logout()
  router.push('/Flex/admin/login')
}
</script>
