<template>
  <div v-if="rankings" class="page-stack">
    <PageHero
      badge="实时热度"
      :title="rankings.overall[0].media.title"
      :description="rankings.overall[0].media.description"
      :media="rankings.overall[0].media"
    >
      <template #actions>
        <RouterLink :to="`/Flex/watch/${rankings.overall[0].media.id}`" class="primary-button">
          打开榜首内容
        </RouterLink>
      </template>
    </PageHero>

    <div class="ranking-layout">
      <section class="content-card">
        <SectionHeader title="全站总榜" description="按内容热度与评分综合排序" />
        <RankList :entries="rankings.overall" />
      </section>
      <section class="content-card">
        <SectionHeader title="电影热榜" description="适合今晚直接开看的电影" />
        <RankList :entries="rankings.movies" />
      </section>
      <section class="content-card">
        <SectionHeader title="剧集热榜" description="追更党可以直接从这里开始" />
        <RankList :entries="rankings.series" />
      </section>
    </div>
  </div>
  <div v-else class="page-status">正在更新榜单...</div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import http from '@/api/http'
import PageHero from '@/components/shared/PageHero.vue'
import RankList from '@/components/shared/RankList.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { debounceRefresh, isMediaRefreshEvent, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'

const rankings = ref(null)

onMounted(loadRankings)

const refreshRankings = debounceRefresh(loadRankings)
useRealtimeRefresh((event) => {
  if (isMediaRefreshEvent(event)) {
    refreshRankings()
  }
})

async function loadRankings() {
  const { data } = await http.get('/rankings')
  rankings.value = data
}
</script>
