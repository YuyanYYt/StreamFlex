<template>
  <header class="app-header">
    <div class="app-header__inner">
      <div class="app-header__left">
        <RouterLink to="/Flex" class="brand-link">
          <span class="brand-link__icon">
            <i class="fa-solid fa-play"></i>
          </span>
          <span class="brand-link__name">StreamFlex</span>
        </RouterLink>

        <nav class="app-nav">
          <RouterLink
            v-for="item in menuItems"
            :key="item.to"
            :to="item.to"
            class="app-nav__link"
            :class="{ 'app-nav__link--active': isActive(item) }"
          >
            {{ item.label }}
          </RouterLink>
        </nav>
      </div>

      <div class="app-header__right">
        <AppSearch
          v-model="keyword"
          placeholder="搜索电影、剧集..."
          suggest
          @submit="submitSearch"
        />

        <button class="profile-chip" type="button" @click="handleProfileClick">
          <span class="profile-chip__icon">
            <img
              v-if="authStore.user?.avatarUrl"
              :src="authStore.user.avatarUrl"
              :alt="`${authStore.user?.nickname || '用户'}头像`"
            >
            <i
              v-else
              :class="authStore.isVip ? 'fa-solid fa-crown' : 'fa-regular fa-user'"
            ></i>
          </span>
          <span class="profile-chip__label">{{ authStore.user?.nickname || '登录 / 注册' }}</span>
        </button>
      </div>
    </div>
  </header>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppSearch from '@/components/layout/AppSearch.vue'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const keyword = ref(route.query.keyword?.toString() || '')

const menuItems = computed(() => {
  const baseItems = [
    { to: '/Flex', label: '首页' },
    { to: '/Flex/movies', label: '电影' },
    { to: '/Flex/series', label: '剧集' },
    { to: '/Flex/hotlist', label: '热榜' },
    { to: '/Flex/vip', label: '会员专区' }
  ]

  if (authStore.isAdmin) {
    baseItems.push({ to: '/Flex/admin', label: '后台' })
  }

  return baseItems
})

watch(
  () => route.query.keyword,
  (value) => {
    keyword.value = value?.toString() || ''
  }
)

function isActive(item) {
  if (item.to === '/Flex') {
    return route.path === '/Flex'
  }

  return route.path.startsWith(item.to)
}

function submitSearch(value) {
  const query = value ? { keyword: value } : {}
  const targetRoute = route.path.startsWith('/Flex/series') ? 'series' : 'movies'

  router.push({
    name: targetRoute,
    query
  })
}

function handleProfileClick() {
  if (authStore.isAuthenticated) {
    router.push('/Flex/profile')
    return
  }

  router.push({
    name: 'login',
    query: {
      redirect: route.fullPath
    }
  })
}
</script>
