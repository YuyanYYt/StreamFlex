<template>
  <div v-if="homeData" class="page-stack">
    <PageHero
      :badge="homeData.heroBadge"
      :title="homeData.hero.title"
      :description="homeData.hero.description"
      :media="homeData.hero"
    >
      <template #actions>
        <RouterLink :to="`/Flex/watch/${homeData.hero.id}`" class="primary-button">
          立即播放
        </RouterLink>
        <RouterLink to="/Flex/movies" class="ghost-button">
          浏览电影库
        </RouterLink>
      </template>
    </PageHero>

    <section
      v-for="section in homeData.sections"
      :key="section.id"
      class="content-card content-card--transparent home-preview-section"
    >
      <SectionHeader
        :title="section.title"
        :description="section.description"
        action-label="查看更多"
        :action-to="sectionRouteMap[section.id]"
      />
      <div class="home-preview-section__grid">
        <MediaGrid :items="section.items" />
      </div>
    </section>
  </div>
  <div v-else class="page-status">正在加载首页内容...</div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import http from '@/api/http'
import MediaGrid from '@/components/shared/MediaGrid.vue'
import PageHero from '@/components/shared/PageHero.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { debounceRefresh, isMediaRefreshEvent, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'

const homeData = ref(null)
const sectionRouteMap = {
  popular: '/Flex/sections/popular',
  latest: '/Flex/sections/latest',
  series: '/Flex/sections/series'
}

onMounted(loadHome)

const refreshHome = debounceRefresh(loadHome)
useRealtimeRefresh((event) => {
  if (isMediaRefreshEvent(event)) {
    refreshHome()
  }
})

async function loadHome() {
  const { data } = await http.get('/home')
  homeData.value = data
}
</script>
