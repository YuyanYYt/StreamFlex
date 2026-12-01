<template>
  <div class="page-stack">
    <PageHero :title="heroTitle" :description="heroDescription" />

    <div class="catalog-layout">
      <CatalogFilters
        :filters="catalogStore.filters"
        :genres="catalogStore.availableGenres"
        :years="catalogStore.availableYears"
        :regions="catalogStore.availableRegions"
        @change="updateQuery"
        @reset="resetFilters"
      />

      <section class="catalog-layout__content">
        <CatalogToolbar
          :total="catalogStore.total"
          :sort="catalogStore.filters.sort"
          :view="catalogStore.filters.view"
          @change-sort="(sort) => updateQuery({ sort })"
          @change-view="(view) => updateQuery({ view })"
        />

        <SemanticMatches :query="semanticQuery" :items="semanticItems" />

        <div v-if="catalogStore.loading" class="page-status">内容加载中...</div>

        <template v-else>
          <MediaGrid
            :items="catalogStore.items"
            :layout="catalogStore.filters.view"
          />

          <div
            v-if="catalogStore.items.length"
            ref="sentinel"
            class="load-more-status"
          >
            <span v-if="catalogStore.loadingMore">正在加载更多内容...</span>
            <span v-else-if="catalogStore.hasMore">向下滚动以加载更多</span>
            <span v-else>已经展示全部内容</span>
          </div>
        </template>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import CatalogFilters from '@/components/catalog/CatalogFilters.vue'
import CatalogToolbar from '@/components/catalog/CatalogToolbar.vue'
import SemanticMatches from '@/components/catalog/SemanticMatches.vue'
import { searchByContent } from '@/api/search'
import MediaGrid from '@/components/shared/MediaGrid.vue'
import PageHero from '@/components/shared/PageHero.vue'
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
let observer

const heroTitle = computed(() => ({ movie: '电影资料库', series: '剧集资料库' })[props.mediaType] || '站内搜索')
const heroDescription = computed(() =>
  ({
    movie: '从院线热片到高分佳作，这里会分批加载更完整的电影片库。',
    series: '适合连续追更的剧集内容都会汇聚在这里，滚动到底会自动加载更多。'
  })[props.mediaType] || ''
)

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
    (entries) => {
      const [entry] = entries
      if (!entry?.isIntersecting) {
        return
      }
      catalogStore.fetchCatalog({ append: true })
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
    view: route.query.view?.toString() || 'grid',
    ...patch
  }

  Object.keys(nextQuery).forEach((key) => {
    if (
      !nextQuery[key] ||
      (nextQuery[key] === 'grid' && key === 'view') ||
      (nextQuery[key] === 'latest' && key === 'sort')
    ) {
      delete nextQuery[key]
    }
  })

  router.push({
    name: route.name,
    query: nextQuery
  })
}

function resetFilters() {
  router.push({
    name: route.name,
    query: {
      keyword: route.query.keyword?.toString() || undefined,
      view: route.query.view === 'list' ? 'list' : undefined
    }
  })
}
</script>
