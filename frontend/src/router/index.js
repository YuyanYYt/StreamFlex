import { createRouter, createWebHistory } from 'vue-router'
import { readToken } from '@/utils/auth-session'

const routes = [
  {
    path: '/',
    redirect: '/Flex'
  },
  {
    path: '/Flex',
    name: 'home',
    component: () => import('@/views/HomeView.vue'),
    meta: { title: '首页' }
  },
  {
    path: '/Flex/movies',
    name: 'movies',
    component: () => import('@/views/CatalogView.vue'),
    props: { mediaType: 'movie' },
    meta: { title: '电影片库' }
  },
  {
    path: '/Flex/series',
    name: 'series',
    component: () => import('@/views/CatalogView.vue'),
    props: { mediaType: 'series' },
    meta: { title: '剧集片库' }
  },
  {
    path: '/Flex/sections/:sectionId',
    name: 'section-feed',
    component: () => import('@/views/SectionFeedView.vue'),
    meta: { title: '精选专区' }
  },
  {
    path: '/Flex/hotlist',
    name: 'hotlist',
    component: () => import('@/views/HotlistView.vue'),
    meta: { title: '热榜' }
  },
  {
    path: '/Flex/vip',
    name: 'vip',
    component: () => import('@/views/VipView.vue'),
    meta: { title: '会员专区' }
  },
  {
    path: '/Flex/watch/:id',
    name: 'watch',
    component: () => import('@/views/WatchView.vue'),
    meta: { title: '视频详情' }
  },
  {
    path: '/Flex/profile',
    name: 'profile',
    component: () => import('@/views/ProfileView.vue'),
    meta: { title: '个人中心', requiresAuth: true }
  },
  {
    path: '/Flex/history',
    name: 'history',
    component: () => import('@/views/HistoryView.vue'),
    meta: { title: '观看记录', requiresAuth: true }
  },
  {
    path: '/Flex/admin',
    name: 'admin',
    component: () => import('@/views/AdminView.vue'),
    meta: { title: '运营后台', requiresAuth: true, requiresAdmin: true, layout: 'admin' }
  },
  {
    path: '/Flex/admin/login',
    name: 'admin-login',
    component: () => import('@/views/AdminLoginView.vue'),
    meta: { title: '管理员登录', layout: 'auth' }
  },
  {
    path: '/Flex/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { title: '登录', layout: 'auth' }
  },
  {
    path: '/Flex/register',
    name: 'register',
    component: () => import('@/views/RegisterView.vue'),
    meta: { title: '注册', layout: 'auth' }
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/Flex'
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to) => {
  const adminToken = readToken('admin')
  const userToken = readToken('user')

  if (to.meta.requiresAdmin && !adminToken) {
    return {
      name: 'admin-login',
      query: {
        redirect: to.fullPath
      }
    }
  }

  if (to.meta.requiresAuth && !to.meta.requiresAdmin && !userToken) {
    return {
      name: 'login',
      query: {
        redirect: to.fullPath
      }
    }
  }

  return true
})

export default router
