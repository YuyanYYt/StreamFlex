<template>
  <WorksArchive
    :title="heroTitle" :heading="heading" :description="heroDescription" :total="catalogStore.total"
    :items="catalogStore.loading ? [] : catalogStore.items" :layout="displayView" :loading="catalogStore.loading"
    :error="catalogStore.loadError" :compact="!mediaType || hasActiveFilters"
  >
    <template #header-controls>
      <div class="catalog-header-controls">
        <AppSearch
          v-if="!mediaType"
          v-model="searchDraft"
          class="catalog-inline-search"
          variant="dark"
          suggest
          placeholder="搜索片名、演员、类型或画面台词线索…"
          @submit="(keyword) => updateQuery({ keyword })"
        />
        <CatalogFilters :filters="catalogStore.filters" :genres="catalogStore.availableGenres" :years="catalogStore.availableYears" :regions="catalogStore.availableRegions" @change="updateQuery" @reset="resetFilters" />
      </div>
    </template>
    <template #search><SemanticMatches :query="semanticQuery" :items="semanticItems" /></template>
    <template #toolbar>
      <CatalogToolbar :total="catalogStore.total" :sort="catalogStore.filters.sort" :view="displayView" @change-sort="(sort) => updateQuery({sort})" @change-view="(view) => updateQuery({view})" />
    </template>
    <template #grid><MediaGrid v-if="catalogStore.items.length && !catalogStore.loading" :items="catalogStore.items" layout="grid" /></template>
    <template #status>
      <div v-if="catalogStore.loading" class="page-status">正在加载片目…</div>
      <div v-else-if="catalogStore.loadError" class="empty-state" role="alert">
        {{ catalogStore.loadError }}
        <button class="ghost-button" type="button" @click="catalogStore.fetchCatalog({ append: catalogStore.hasMore })">重新加载</button>
      </div>
      <div v-else-if="catalogStore.items.length" ref="sentinel" class="load-more-status">
        <span v-if="catalogStore.loadingMore">正在加载更多内容…</span>
        <span v-else-if="catalogStore.hasMore">向下滚动以加载更多</span><span v-else>已展示全部片目</span>
      </div>
    </template>
  </WorksArchive>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import CatalogFilters from '@/components/catalog/CatalogFilters.vue'
import CatalogToolbar from '@/components/catalog/CatalogToolbar.vue'
import SemanticMatches from '@/components/catalog/SemanticMatches.vue'
import AppSearch from '@/components/layout/AppSearch.vue'
import { searchByContent } from '@/api/search'
import MediaGrid from '@/components/shared/MediaGrid.vue'
import WorksArchive from '@/components/catalog/WorksArchive.vue'
import { useCatalogStore } from '@/stores/catalog'
import { debounceRefresh, isMediaRefreshEvent, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'

const props = defineProps({
  mediaType: {
    type: String,
    default: ''
  }
})

const route = useRoute()
const router = useRouter()
const catalogStore = useCatalogStore()
const sentinel = ref(null)
const semanticQuery = ref('')
const semanticItems = ref([])
const searchDraft = ref(route.query.keyword?.toString() || '')
let observer

const heroTitle = computed(() => ({ movie: '电影片库', series: '剧集片库' })[props.mediaType] || '站内搜索')
const heading = computed(() => ({ movie: 'Cinema & Moving Images.', series: 'Series & Serial Worlds.' })[props.mediaType] || 'Search the Archive.')
const displayView = computed(() => route.query.view === 'grid' ? 'grid' : 'list')
const hasActiveFilters = computed(() => Boolean(
  route.query.keyword || route.query.genre || route.query.year || route.query.region
))
const heroDescription = computed(() => {
  const keyword = route.query.keyword?.toString().trim()
  return keyword ? `“${keyword}” 的搜索结果` : (!props.mediaType ? '输入片名、类型或台词细节，直接检索影片与画面时间点。' : heroTitle.value)
})

watch(() => route.query.keyword, (value) => {
  searchDraft.value = value?.toString() || ''
})

const dataQueryKey = computed(() => JSON.stringify({
  mediaType: props.mediaType,
  keyword: route.query.keyword?.toString() || '',
  genre: route.query.genre?.toString() || '',
  year: route.query.year?.toString() || '',
  region: route.query.region?.toString() || '',
  sort: route.query.sort?.toString() || 'latest'
}))

watch(
  dataQueryKey,
  async () => {
    catalogStore.syncFromRoute(route, props.mediaType)
    await catalogStore.fetchCatalog()
    await nextTick()
    reconnectObserver()
  },
  { immediate: true }
)

// Content-level search runs beside the title/keyword catalog search and never blocks it.
watch(
  [() => route.query.keyword?.toString().trim() || '', () => props.mediaType],
  async ([keyword, mediaType], _previous, onCleanup) => {
    semanticQuery.value = keyword
    semanticItems.value = []
    if (keyword.length < 2) {
      return
    }
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    try {
      const data = await searchByContent(keyword, 6, controller.signal)
      if (!controller.signal.aborted) {
        semanticItems.value = (data.items ?? []).filter(item => !mediaType || item.media.type === mediaType)
      }
    } catch (error) {
      // The catalog results still answer the search when AI retrieval is unavailable.
    }
  },
  { immediate: true }
)

watch(
  () => route.query.view,
  () => {
    catalogStore.syncFromRoute(route, props.mediaType)
  },
  { immediate: true }
)

watch(sentinel, () => {
  reconnectObserver()
})

const refreshCatalog = debounceRefresh(async () => {
  catalogStore.syncFromRoute(route, props.mediaType)
  await catalogStore.fetchCatalog()
  await nextTick()
  reconnectObserver()
})

useRealtimeRefresh((event) => {
  if (isMediaRefreshEvent(event)) {
    refreshCatalog()
  }
})

onBeforeUnmount(() => {
  observer?.disconnect()
})

function reconnectObserver() {
  observer?.disconnect()

  if (!sentinel.value || !catalogStore.hasMore) {
    return
  }

  observer = new IntersectionObserver(
    async (entries) => {
      const [entry] = entries
      if (!entry?.isIntersecting) {
        return
      }
      await catalogStore.fetchCatalog({ append: true })
      await nextTick()
      reconnectObserver()
    },
    {
      rootMargin: '220px 0px'
    }
  )

  observer.observe(sentinel.value)
}

function updateQuery(patch) {
  const nextQuery = {
    keyword: route.query.keyword?.toString() || '',
    genre: route.query.genre?.toString() || '',
    year: route.query.year?.toString() || '',
    region: route.query.region?.toString() || '',
    sort: route.query.sort?.toString() || 'latest',
    view: displayView.value,
    ...patch
  }

  Object.keys(nextQuery).forEach((key) => {
    if (
      !nextQuery[key] ||
      (nextQuery[key] === 'list' && key === 'view') ||
      (nextQuery[key] === 'latest' && key === 'sort')
    ) {
      delete nextQuery[key]
    }
  })

  router.push({
    name: route.name,
    query: nextQuery,
    hash: patch.view || patch.sort ? '#film-archive-index' : ''
  })
}

function resetFilters() {
  router.push({
    name: route.name,
    query: {
      keyword: route.query.keyword?.toString() || undefined,
      view: displayView.value === 'grid' ? 'grid' : undefined
    }
  })
}
</script>

<style scoped>
.catalog-header-controls {
  display: flex;
  flex-direction: column;
  gap: 14px;
  flex: 1 1 auto;
  min-width: min(100%, 320px);
}
.catalog-inline-search {
  max-width: 520px;
}
</style>
