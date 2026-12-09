<template>
  <WorksArchive :title="sectionData?.title || '精选专区'" heading="Curated Collections." label="SELECTED WORKS &amp; WORLDS"
    :description="sectionData?.description" :items="loading ? [] : items" :total="sectionData?.total || 0" :layout="displayView" :loading="loading" :error="loadError">
    <template #toolbar>
      <div v-if="items.length" class="section-feed-toolbar">
        <p>共收录 <strong>{{ sectionData?.total || items.length }}</strong> 部影片</p>
        <div class="view-switch">
          <button type="button" class="view-switch__button" aria-label="海报网格" :aria-pressed="displayView === 'grid'" :class="{ 'view-switch__button--active': displayView === 'grid' }" @click="displayView = 'grid'">
            <i class="fa-solid fa-border-all"></i>
          </button>
          <button type="button" class="view-switch__button" aria-label="条目列表" :aria-pressed="displayView === 'list'" :class="{ 'view-switch__button--active': displayView === 'list' }" @click="displayView = 'list'">
            <i class="fa-solid fa-list-ul"></i>
          </button>
        </div>
      </div>
    </template>
    <template #grid>
      <MediaGrid v-if="items.length && !loading" :items="items" layout="grid" />
    </template>
    <template #status>
      <div v-if="loading" class="page-status">正在加载专区内容…</div>
      <div v-else-if="loadError" class="empty-state" role="alert">
        <h3>{{ loadError }}</h3>
        <div class="section-feed-retry">
          <button class="primary-button" type="button" @click="fetchSection(route.params.sectionId?.toString())">重新加载</button>
        </div>
      </div>
      <div v-else-if="items.length" ref="sentinel" class="load-more-status">
        <span v-if="loadingMore">正在加载更多内容…</span><span v-else-if="hasMore">向下滚动以加载更多</span><span v-else>已展示全部片目</span>
      </div>
    </template>
  </WorksArchive>
</template>
<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import http from '@/api/http'
import WorksArchive from '@/components/catalog/WorksArchive.vue'
import MediaGrid from '@/components/shared/MediaGrid.vue'
import { debounceRefresh, isMediaRefreshEvent, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'

const route = useRoute()
const sectionData = ref(null)
const items = ref([])
const page = ref(1)
const hasMore = ref(false)
const loading = ref(false)
const loadingMore = ref(false)
const loadError = ref('')
const displayView = ref('grid')
const sentinel = ref(null)
let requestSequence = 0
let observer

watch(
  () => route.params.sectionId,
  async (sectionId) => {
    if (!sectionId) {
      return
    }
    sectionData.value = null
    items.value = []
    hasMore.value = false
    page.value = 1
    await fetchSection(sectionId.toString())
    await nextTick()
    reconnectObserver()
  },
  { immediate: true }
)

watch(sentinel, () => {
  reconnectObserver()
})

const refreshSection = debounceRefresh(() => {
  if (sectionData.value) {
    fetchSection(sectionData.value.id)
  }
})

useRealtimeRefresh((event) => {
  if (isMediaRefreshEvent(event)) {
    refreshSection()
  }
})

onBeforeUnmount(() => {
  observer?.disconnect()
})

async function fetchSection(sectionId, append = false) {
  if (append) {
    if (!hasMore.value || loading.value || loadingMore.value) {
      return
    }
    loadingMore.value = true
  } else {
    loading.value = true
  }

  const sequence = ++requestSequence
  const targetPage = append ? page.value + 1 : 1

  try {
    loadError.value = ''
    const { data } = await http.get(`/sections/${sectionId}`, {
      params: {
        page: targetPage,
        pageSize: 18
      }
    })

    if (sequence !== requestSequence) return
    sectionData.value = data
    page.value = data.page
    hasMore.value = data.hasMore
    items.value = append ? mergeItems(items.value, data.items) : data.items
  } catch (error) {
    if (sequence === requestSequence && !append) {
      loadError.value = '专区内容暂时无法加载'
    }
  } finally {
    if (sequence === requestSequence) {
      loading.value = false
      loadingMore.value = false
    }
  }
}

function reconnectObserver() {
  observer?.disconnect()

  if (!sentinel.value || !hasMore.value || !sectionData.value) {
    return
  }

  observer = new IntersectionObserver(
    async (entries) => {
      const [entry] = entries
      if (!entry?.isIntersecting) {
        return
      }
      await fetchSection(sectionData.value.id, true)
      await nextTick()
      reconnectObserver()
    },
    {
      rootMargin: '220px 0px'
    }
  )

  observer.observe(sentinel.value)
}

function mergeItems(existingItems, nextItems) {
  const seenIds = new Set(existingItems.map((item) => item.id))
  return existingItems.concat(nextItems.filter((item) => !seenIds.has(item.id)))
}
</script>

<style scoped>
.section-feed-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding-bottom: 12px;
  margin-bottom: 22px;
  border-bottom: 1px solid var(--ink);
}
.section-feed-toolbar p {
  margin: 0;
  font-size: 13px;
  color: var(--muted);
}
.section-feed-toolbar strong {
  margin-inline: 3px;
  font-family: var(--font-mono);
  font-size: 18px;
  color: var(--ink);
}
.section-feed-toolbar .view-switch {
  gap: 3px;
}
.section-feed-toolbar .view-switch__button {
  width: 34px;
  height: 33px;
  border-radius: 3px;
  border: 1px solid var(--line-strong);
  background: var(--paper-elevated);
  color: var(--ink);
}
.section-feed-toolbar .view-switch__button--active {
  background: var(--dark-room);
  border-color: var(--dark-room);
  color: var(--paper);
}
.section-feed-retry {
  margin-top: 14px;
}
</style>
