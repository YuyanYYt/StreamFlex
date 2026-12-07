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
    path: '/Flex/search',
    name: 'search',
    component: () => import('@/views/CatalogView.vue'),
    meta: { title: '站内搜索' }
  },
  {
    path: '/Flex/sections/:sectionId',
    name: 'section-feed',
    component: () => import('@/views/SectionFeedView.vue'),
    meta: { title: '精选专区' }
  },
  {
    path: '/Flex/about',
    name: 'guide',
    component: () => import('@/views/GuideView.vue'),
    meta: { title: '观影指南' }
  },
  {
    path: '/Flex/lab',
    name: 'optical-lab',
    component: () => import('@/views/OpticalLabView.vue'),
    meta: { title: '影像实验室' }
  },
  {
    path: '/Flex/hotlist',
    name: 'hotlist',
    component: () => import('@/views/HotlistView.vue'),
    meta: { title: '热榜', inPlaceQuery: true }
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
    meta: { title: '个人中心', requiresAuth: true, inPlaceQuery: true }
  },
  {
    path: '/Flex/history',
    name: 'history',
    component: () => import('@/views/HistoryView.vue'),
    meta: { title: '观看记录', requiresAuth: true }
  },
  {
    path: '/Flex/admin/login',
    name: 'admin-login',
    component: () => import('@/views/AdminLoginView.vue'),
    meta: { title: '管理员登录', layout: 'auth' }
  },
  {
    path: '/Flex/admin',
    name: 'admin',
    component: () => import('@/views/AdminView.vue'),
    redirect: { name: 'admin-dashboard' },
    meta: { title: '运营后台', requiresAuth: true, requiresAdmin: true, layout: 'admin' },
    children: [
      {
        path: 'dashboard',
        name: 'admin-dashboard',
        component: () => import('@/views/admin/AdminDashboardView.vue'),
        meta: {
          title: '运营后台 - 仪表盘',
          adminSection: 'dashboard',
          workspaceTitle: '核心指标与站内趋势',
          workspaceDescription: '先看全站播放、完播、活跃用户和最近更新，快速判断今天的运营状态。'
        }
      },
      {
        path: 'media/:mediaId?',
        name: 'admin-media',
        component: () => import('@/views/admin/AdminMediaView.vue'),
        meta: {
          title: '运营后台 - 视频库',
          adminSection: 'media',
          inPlaceParams: true,
          workspaceTitle: '视频库管理',
          workspaceDescription: '统一维护视频标题、分类、状态、排序权重和发布时间，不再进入用户观看页。'
        }
      },
      {
        path: 'uploads/:mediaId?',
        name: 'admin-uploads',
        component: () => import('@/views/admin/AdminUploadsView.vue'),
        meta: {
          title: '运营后台 - 上传中心',
          adminSection: 'uploads',
          inPlaceParams: true,
          workspaceTitle: '上传中心',
          workspaceDescription: '集中上传封面和视频，读取文件元数据并创建草稿或直接发布。'
        }
      },
      {
        path: 'analytics/:mediaId?',
        name: 'admin-analytics',
        component: () => import('@/views/admin/AdminAnalyticsView.vue'),
        meta: {
          title: '运营后台 - 数据分析',
          adminSection: 'analytics',
          inPlaceParams: true,
          workspaceTitle: '单视频与全局分析',
          workspaceDescription: '聚焦播放量、完播率、收藏、评论和最近播放时间，帮助判断内容表现。'
        }
      },
      {
        path: 'users',
        name: 'admin-users',
        component: () => import('@/views/admin/AdminUsersView.vue'),
        meta: {
          title: '运营后台 - 用户管理',
          adminSection: 'users',
          workspaceTitle: '用户管理',
          workspaceDescription: '管理会员状态、停用状态和活跃用户，支持运营侧快速干预。'
        }
      },
      {
        path: 'comments/:mediaId?',
        name: 'admin-comments',
        component: () => import('@/views/admin/AdminCommentsView.vue'),
        meta: {
          title: '运营后台 - 评论管理',
          adminSection: 'comments',
          inPlaceParams: true,
          workspaceTitle: '评论管理',
          workspaceDescription: '选择视频后进入独立评论审核页，保留筛选、隐藏、恢复和删除能力。'
        }
      }
    ]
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
  scrollBehavior(to, from, saved) {
    if (saved) return { ...saved, behavior: 'instant' }
    if (to.name && to.name === from.name && to.meta.inPlaceParams) return false
    if (to.path !== from.path) return { top: 0, behavior: 'instant' }
  },
  routes
})

const legacyAdminRouteMap = {
  dashboard: 'admin-dashboard',
  media: 'admin-media',
  uploads: 'admin-uploads',
  analytics: 'admin-analytics',
  users: 'admin-users',
  comments: 'admin-comments'
}

router.beforeEach((to) => {
  if (to.meta.requiresAdmin && to.query.tab) {
    const tab = Array.isArray(to.query.tab) ? to.query.tab[0]?.toString() : to.query.tab.toString()
    const routeName = legacyAdminRouteMap[tab] || 'admin-dashboard'
    const mediaId = Array.isArray(to.query.mediaId) ? to.query.mediaId[0]?.toString() : to.query.mediaId?.toString()

    return {
      name: routeName,
      params: mediaId ? { mediaId } : {},
      replace: true
    }
  }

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
