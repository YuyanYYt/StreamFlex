<template>
  <div class="page-stack">
    <div v-if="loading && !sectionData" class="page-status">正在加载专区内容...</div>

    <template v-else-if="sectionData">
      <PageHero
        :title="sectionData.title"
        :description="sectionData.description"
      />

      <section class="content-card">
        <SectionHeader
          :title="sectionData.title"
          :description="`当前已加载 ${items.length} / ${sectionData.total} 条内容`"
        />
        <MediaGrid :items="items" />
        <div v-if="items.length" ref="sentinel" class="load-more-status">
          <span v-if="loadingMore">正在加载更多内容...</span>
          <span v-else-if="hasMore">向下滚动以加载更多</span>
          <span v-else>已经展示全部内容</span>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import http from '@/api/http'
import MediaGrid from '@/components/shared/MediaGrid.vue'
import PageHero from '@/components/shared/PageHero.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { debounceRefresh, isMediaRefreshEvent, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'

const route = useRoute()
const sectionData = ref(null)
const items = ref([])
const page = ref(1)
const hasMore = ref(false)
const loading = ref(false)
const loadingMore = ref(false)
const sentinel = ref(null)
let observer

watch(
  () => route.params.sectionId,
  async (sectionId) => {
    if (!sectionId) {
      return
    }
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

  const targetPage = append ? page.value + 1 : 1

  try {
    const { data } = await http.get(`/sections/${sectionId}`, {
      params: {
        page: targetPage,
        pageSize: 18
      }
    })

    sectionData.value = data
    page.value = data.page
    hasMore.value = data.hasMore
    items.value = append ? mergeItems(items.value, data.items) : data.items
  } finally {
    loading.value = false
    loadingMore.value = false
  }
}

function reconnectObserver() {
  observer?.disconnect()

  if (!sentinel.value || !hasMore.value || !sectionData.value) {
    return
  }

  observer = new IntersectionObserver(
    (entries) => {
      const [entry] = entries
      if (!entry?.isIntersecting) {
        return
      }
      fetchSection(sectionData.value.id, true)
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
