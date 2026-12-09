<template>
  <section class="content-card admin-panel">
    <SectionHeader
      title="数据分析"
      description="聚合全站播放趋势，并支持按视频查看播放、完播、收藏和评论表现。"
    >
      <template #action>
        <button class="ghost-button" type="button" :disabled="loadingSelection" @click="refreshAll">
          {{ loadingSelection ? '刷新中...' : '刷新数据' }}
        </button>
      </template>
    </SectionHeader>

    <div class="admin-analytics-layout">
      <section class="admin-subpanel">
        <SectionHeader title="全站趋势" description="这里汇总最近 7 天全站播放、完播与 UV 数据。" />
        <AdminTrendChart
          :points="dashboardTrend"
          title="全站近 7 天"
          description="适合快速查看运营波峰、投放结果和内容拉新效果。"
        />
      </section>

      <section class="admin-subpanel">
        <SectionHeader title="选择视频" description="选择一个视频查看单独的数据表现。" />
        <div class="admin-toolbar admin-analytics-panel__toolbar">
          <label class="admin-field">
            <span>视频</span>
            <select v-model="selectedMediaId" @change="handleSelect">
              <option value="">请选择一个视频</option>
              <option v-for="item in availableMedia" :key="item.id" :value="item.id">
                {{ item.title }} · {{ typeLabel(item.type) }}
              </option>
            </select>
          </label>
        </div>

        <div v-if="adminStore.mediaAnalyticsLoading" class="page-status">正在加载单视频数据...</div>

        <template v-else-if="adminStore.mediaAnalytics">
          <div class="info-grid admin-analytics-panel__kpis">
            <div class="info-tile">
              <span>视频标题</span>
              <strong>{{ adminStore.mediaAnalytics.title }}</strong>
            </div>
            <div class="info-tile">
              <span>状态</span>
              <strong>{{ statusLabel(adminStore.mediaAnalytics.status) }}</strong>
            </div>
            <div class="info-tile">
              <span>总播放量</span>
              <strong>{{ adminStore.mediaAnalytics.totalViews }}</strong>
            </div>
            <div class="info-tile">
              <span>运行期新增播放</span>
              <strong>{{ adminStore.mediaAnalytics.runtimeViews }}</strong>
            </div>
            <div class="info-tile">
              <span>完播次数</span>
              <strong>{{ adminStore.mediaAnalytics.completionCount }}</strong>
            </div>
            <div class="info-tile">
              <span>完播率</span>
              <strong>{{ adminStore.mediaAnalytics.completionRate }}%</strong>
            </div>
            <div class="info-tile">
              <span>收藏数</span>
              <strong>{{ adminStore.mediaAnalytics.favoritesCount }}</strong>
            </div>
            <div class="info-tile">
              <span>评论数</span>
              <strong>{{ adminStore.mediaAnalytics.commentsCount }}</strong>
            </div>
            <div class="info-tile info-tile--wide">
              <span>最近播放时间</span>
              <strong>{{ formatDateTime(adminStore.mediaAnalytics.lastViewedAt) }}</strong>
            </div>
          </div>

          <div class="admin-dashboard-grid admin-analytics-panel__charts">
            <section class="admin-subpanel">
              <AdminTrendChart
                :points="adminStore.mediaAnalytics.trend7d"
                title="近 7 天单视频趋势"
                description="便于判断近期投放和内容更新是否带来播放提升。"
              />
            </section>
            <section class="admin-subpanel">
              <AdminTrendChart
                :points="adminStore.mediaAnalytics.trend30d"
                title="近 30 天单视频趋势"
                description="用于对比中长期表现、完播稳定性和自然增长。"
              />
            </section>
          </div>
        </template>

        <div v-else class="empty-state empty-state--compact">
          <h3>还没有选择视频</h3>
          <p>从上方选择一个视频后，这里会展示单视频的数据分析结果。</p>
        </div>
      </section>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdminTrendChart from '@/components/admin/AdminTrendChart.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import {
  REALTIME_EVENTS,
  debounceRefresh,
  isMediaRefreshEvent,
  matchesMedia,
  useRealtimeRefresh
} from '@/composables/useRealtimeRefresh'
import { useAdminStore } from '@/stores/admin'
import { useToastStore } from '@/stores/toast'

const adminStore = useAdminStore()
const toastStore = useToastStore()
const route = useRoute()
const router = useRouter()
const loadingSelection = ref(false)
const selectedMediaId = ref('')
const mediaOptions = ref([])

const dashboardTrend = computed(() => adminStore.dashboard?.playTrend7d || [])

const availableMedia = computed(() => {
  const merged = new Map()
  ;[
    ...(adminStore.dashboard?.topViewedMedia || []),
    ...(adminStore.dashboard?.recentMedia || []),
    ...mediaOptions.value
  ].forEach((item) => {
    if (!merged.has(item.id)) {
      merged.set(item.id, item)
    }
  })
  return Array.from(merged.values())
})

onMounted(async () => {
  loadingSelection.value = true
  try {
    if (!adminStore.dashboard) {
      await adminStore.fetchDashboard()
    }
    const mediaPage = await adminStore.fetchMedia({
      sort: 'views',
      page: 1,
      pageSize: 50
    })
    mediaOptions.value = mediaPage.items

    await syncAnalyticsFromRoute({ preferFirst: true })
  } catch (error) {
    toastStore.error('分析数据加载失败')
  } finally {
    loadingSelection.value = false
  }
})

watch(
  () => route.params.mediaId,
  () => {
    if (route.name === 'admin-analytics') syncAnalyticsFromRoute()
  }
)

const refreshAnalytics = debounceRefresh(() => {
  refreshAll()
})

useRealtimeRefresh((event) => {
  if (
    isMediaRefreshEvent(event) ||
    event.type === REALTIME_EVENTS.HISTORY_CHANGED ||
    event.type === REALTIME_EVENTS.USER_CHANGED
  ) {
    if (!selectedMediaId.value || matchesMedia(event, selectedMediaId.value)) {
      refreshAnalytics()
    }
  }
})

async function refreshAll() {
  loadingSelection.value = true
  try {
    await adminStore.fetchDashboard()
    const mediaPage = await adminStore.fetchMedia({
      sort: 'views',
      page: 1,
      pageSize: 50
    })
    mediaOptions.value = mediaPage.items
    if (selectedMediaId.value) {
      await fetchAnalytics(selectedMediaId.value)
    }
  } catch (error) {
    toastStore.error('分析数据刷新失败')
  } finally {
    loadingSelection.value = false
  }
}

async function handleSelect() {
  if (!selectedMediaId.value) {
    adminStore.clearMediaAnalytics()
    router.replace({ name: 'admin-analytics' })
    return
  }

  await fetchAnalytics(selectedMediaId.value)
}

async function fetchAnalytics(mediaId) {
  try {
    const result = await adminStore.fetchMediaAnalytics(mediaId)
    if (!result || selectedMediaId.value !== mediaId || route.name !== 'admin-analytics') return
    if (route.params.mediaId?.toString() !== mediaId) {
      router.replace({ name: 'admin-analytics', params: { mediaId } })
    }
  } catch (error) {
    if (selectedMediaId.value === mediaId && route.name === 'admin-analytics') toastStore.error(error.message || '单视频分析加载失败')
  }
}

async function syncAnalyticsFromRoute({ preferFirst = false } = {}) {
  const mediaId = route.params.mediaId?.toString() || (preferFirst ? availableMedia.value[0]?.id : '') || ''

  if (!mediaId) {
    selectedMediaId.value = ''
    adminStore.clearMediaAnalytics()
    return
  }

  if (selectedMediaId.value === mediaId && adminStore.mediaAnalytics) {
    return
  }

  selectedMediaId.value = mediaId
  await fetchAnalytics(mediaId)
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
    return '暂无播放记录'
  }

  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  }).format(new Date(value))
}
</script>

<style scoped>
.admin-analytics-layout {
  display: grid;
  gap: 1rem;
}

.admin-analytics-panel__toolbar {
  margin-bottom: 1rem;
}

.admin-analytics-panel__charts {
  margin-top: 1rem;
}

.admin-analytics-panel__kpis {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.admin-analytics-panel__kpis .info-tile strong {
  font-family: var(--studio-display);
  font-size: clamp(1.15rem, 1.8vw, 1.55rem);
  font-weight: 650;
  letter-spacing: -0.03em;
}

.info-tile--wide {
  grid-column: 1 / -1;
}

@media (max-width: 900px) {
  .admin-analytics-panel__kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
