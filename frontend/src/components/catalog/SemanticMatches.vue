<template>
  <section v-if="items.length" class="content-card semantic-matches" data-testid="semantic-matches">
    <SectionHeader
      title="AI 内容匹配"
      :description="`不只匹配标题：在已解析视频的画面与声音内容中找到与“${query}”相关的片段。`"
    />
    <div class="rank-list">
      <RouterLink
        v-for="(item, index) in items"
        :key="item.media.id"
        class="rank-list__item semantic-matches__item"
        data-testid="semantic-match"
        :to="{
          name: 'watch',
          params: { id: item.media.id },
          query: item.endSeconds > item.startSeconds ? { t: Math.floor(item.startSeconds) } : {}
        }"
      >
        <span class="rank-list__index">{{ index + 1 }}</span>
        <img :src="item.media.posterUrl" :alt="item.media.title" class="rank-list__poster">
        <div class="rank-list__body">
          <h3>{{ item.media.title }}</h3>
          <p>
            <template v-if="item.momentTitle">{{ item.momentTitle }} · </template>{{ item.snippet }}
          </p>
        </div>
        <span class="rank-list__score">
          {{ item.endSeconds > item.startSeconds ? formatTimestamp(item.startSeconds) : '全片' }}
        </span>
      </RouterLink>
    </div>
  </section>
</template>

<script setup>
import { RouterLink } from 'vue-router'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { formatTimestamp } from '@/utils/formatters'

defineProps({
  query: {
    type: String,
    default: ''
  },
  items: {
    type: Array,
    default: () => []
  }
})
</script>

<style scoped>
.semantic-matches {
  margin-bottom: 1.2rem;
}

.semantic-matches__item {
  grid-template-columns: 2rem 5rem minmax(0, 1fr) auto;
  color: inherit;
  text-decoration: none;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}

.semantic-matches__item:hover {
  transform: translateY(-1px);
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.08);
}

.semantic-matches__item p {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}
</style>
