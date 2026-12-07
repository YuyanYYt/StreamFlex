<template>
  <section class="content-card admin-panel">
    <SectionHeader title="运营概览" description="全站内容、观众与近七日播放表现。">
      <template #action>
        <button class="ghost-button" type="button" :disabled="adminStore.dashboardLoading" @click="loadDashboard">
          {{ adminStore.dashboardLoading ? '刷新中...' : '刷新数据' }}
        </button>
      </template>
    </SectionHeader>

    <div v-if="adminStore.dashboardLoading && !adminStore.dashboard" class="page-status">正在加载后台数据...</div>
    <div v-else-if="loadError && !adminStore.dashboard" class="empty-state empty-state--compact" role="alert">
      <h3>{{ loadError }}</h3>
      <p><button class="ghost-button" type="button" @click="loadDashboard">重试加载</button></p>
    </div>

    <template v-else-if="adminStore.dashboard">
      <div class="admin-stats-grid studio-stats">
        <article v-for="(stat,i) in overviewCards" :key="stat.label" class="admin-stat-card studio-stat"
          @pointerenter="activeMetric = i" @pointerleave="activeMetric = -1">
          <div class="studio-stat__plate" aria-hidden="true">
            <ExperimentCanvas :id="plates[i].id" :params="plates[i].params" :paused="activeMetric !== i" />
          </div>
          <span>{{ stat.label }}</span>
          <strong>{{ stat.value }}</strong>
          <small>{{ stat.note }}</small>
        </article>
      </div>

      <section class="admin-subpanel admin-dashboard-panel__trend">
        <AdminTrendChart
          :points="adminStore.dashboard.playTrend7d"
          title="近 7 天播放趋势"
          description="播放、完播和去重 UV 会随着真实播放行为实时累加。"
        />
      </section>

      <div class="admin-dashboard-grid">
        <section class="admin-subpanel">
          <SectionHeader title="播放量排行" description="当前最能带动观看的内容，适合优先跟进运营动作。" />
          <div class="admin-media-list admin-media-list--compact">
            <article
              v-for="item in adminStore.dashboard.topViewedMedia"
              :key="item.id"
              class="admin-media-row"
            >
              <div class="admin-media-row__poster-frame">
                <img :src="archivePoster(item)" :alt="item.title" class="admin-media-row__poster" loading="lazy" decoding="async">
              </div>
              <div class="admin-media-row__body">
                <h3>{{ item.title }}</h3>
                <p>{{ typeLabel(item.type) }} · {{ item.year }} · {{ item.region }}</p>
              </div>
              <div class="admin-media-row__stats">
                <strong>{{ item.viewCount }}</strong>
                <span>播放</span>
              </div>
            </article>
          </div>
        </section>

        <section class="admin-subpanel">
          <SectionHeader title="最近更新" description="优先关注最近上新或刚修改过的视频内容。" />
          <div class="admin-media-list admin-media-list--compact">
            <article
              v-for="item in adminStore.dashboard.recentMedia"
              :key="item.id"
              class="admin-media-row"
            >
              <div class="admin-media-row__poster-frame">
                <img :src="archivePoster(item)" :alt="item.title" class="admin-media-row__poster" loading="lazy" decoding="async">
              </div>
              <div class="admin-media-row__body">
                <h3>{{ item.title }}</h3>
                <p>{{ formatDateTime(item.updatedAt || item.createdAt) }}</p>
              </div>
              <div class="admin-media-row__stats">
                <strong>{{ statusLabel(item.status) }}</strong>
                <span>{{ item.badge || '已保存' }}</span>
              </div>
            </article>
          </div>
        </section>

        <section class="admin-subpanel">
          <SectionHeader title="最新评论" description="快速发现需要处理的用户反馈。" />
          <div class="admin-activity-list">
            <article
              v-for="comment in adminStore.dashboard.recentComments"
              :key="comment.id"
              class="admin-activity-item"
            >
              <div>
                <h3>{{ comment.nickname }} · {{ comment.mediaTitle }}</h3>
                <p>{{ comment.content }}</p>
              </div>
              <span>{{ formatDateTime(comment.createdAt) }}</span>
            </article>
          </div>
        </section>

        <section class="admin-subpanel">
          <SectionHeader title="活跃用户" description="收藏、评论和观看记录都比较积极的用户。" />
          <div class="admin-activity-list">
            <article
              v-for="user in adminStore.dashboard.activeUsers"
              :key="user.id"
              class="admin-activity-item"
            >
              <div>
                <h3>{{ user.nickname }}</h3>
                <p>{{ user.email }}</p>
              </div>
              <span>{{ user.commentsCount }} 评论 / {{ user.historyCount }} 记录</span>
            </article>
          </div>
        </section>
      </div>
    </template>
  </section>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
import { computed, onMounted, ref } from 'vue'
import ExperimentCanvas from '@/components/lab/ExperimentCanvas.vue'
import { experimentDefaults } from '@/components/lab/experimentRenderers'
import AdminTrendChart from '@/components/admin/AdminTrendChart.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { debounceRefresh, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'
import { useAdminStore } from '@/stores/admin'

const adminStore = useAdminStore()
const activeMetric = ref(-1)
const loadError = ref('')
const plates = Array.from({ length: 6 }, (_, i) => {
  const id = 'exp-0' + (i + 1)
  return { id, params: experimentDefaults(id) }
})

const overviewCards = computed(() => {
  const overview = adminStore.dashboard?.overview
  if (!overview) {
    return []
  }

  return [
    { label: '内容总数', value: overview.mediaCount, note: `${overview.publishedMediaCount} 条已发布` },
    { label: '内容结构', value: `${overview.movieCount}/${overview.seriesCount}`, note: '电影 / 剧集' },
    { label: '用户规模', value: overview.userCount, note: `${overview.vipUserCount} 位会员，${overview.disabledUserCount} 位停用` },
    { label: '评论总数', value: overview.commentCount, note: '包含可见与隐藏评论' },
    { label: '总播放量', value: overview.totalViews, note: `近 7 天新增 ${overview.viewsLast7Days}` },
    { label: '完播率', value: `${overview.completionRate}%`, note: `收藏 ${overview.totalFavorites} / 历史 ${overview.totalHistoryEntries}` }
  ]
})

onMounted(() => {
  if (!adminStore.dashboard) {
    loadDashboard()
  }
})

const refreshDashboard = debounceRefresh(loadDashboard)
useRealtimeRefresh((event) => {
  if (event.type !== 'CONNECTED' && event.type !== 'PONG') {
    refreshDashboard()
  }
})

function loadDashboard() {
  loadError.value = ''
  adminStore.fetchDashboard().catch(() => {
    loadError.value = '后台概览数据加载失败'
  })
}

function typeLabel(value) {
  return value === 'movie' ? '电影' : '剧集'
}

function statusLabel(value) {
  return ({
    DRAFT: '草稿',
    PUBLISHED: '已发布',
    HIDDEN: '已隐藏'
  })[value] || value
}

function formatDateTime(value) {
  if (!value) {
    return '刚刚'
  }
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  }).format(new Date(value))
}
</script>

<style scoped>
.studio-shell .studio-stats { gap: 10px; padding: 0; background: transparent; }
.studio-shell .studio-stat { position: relative; overflow: hidden; isolation: isolate; background: #16171a; border: 1px solid #393b3f; border-radius: 10px; color: #f3f1ec; min-height: 152px; transition: border-color .18s ease; }
.studio-shell .studio-stat:hover { border-color: rgba(34, 197, 94, 0.45); }
.studio-stat__plate { position: absolute; inset: 0 0 0 auto; width: 62%; z-index: -1; opacity: .65; mask-image: linear-gradient(90deg, transparent, #000 80%); }
.studio-stat__plate canvas { display: block; width: 100%; height: 100%; }
.studio-shell .studio-stat > span, .studio-shell .studio-stat > small { z-index: 1; position: relative; color: #e2dfd8; }
.studio-shell .studio-stat > strong { color: #fff; width: fit-content; }
@media(max-width: 650px) {
  .studio-shell .studio-stat { min-height: 130px; }
  .studio-stat__plate { opacity: .45; }
}

.admin-dashboard-panel__trend {
  margin-top: 1rem;
}
</style>
