<template>
  <div class="profile-overview">
    <section class="content-card profile-overview__summary-card">
      <SectionHeader title="基础信息" />
      <div class="info-grid">
        <div class="info-tile">
          <span>邮箱</span>
          <strong>{{ profile.user.email }}</strong>
        </div>
        <div class="info-tile">
          <span>手机号</span>
          <strong>{{ profile.user.phoneMasked || '未填写' }}</strong>
        </div>
        <div class="info-tile">
          <span>会员状态</span>
          <strong>{{ profile.user.vipActive ? 'Pro 已开通' : '未开通' }}</strong>
        </div>
        <div class="info-tile">
          <span>互动数据</span>
          <strong>{{ profile.overview.favoriteCount }} 收藏 · {{ profile.overview.commentCount }} 评论</strong>
        </div>
      </div>
    </section>

    <section class="content-card">
      <SectionHeader
        title="继续观看"
        action-label="查看更多"
        action-to="/Flex/history"
      />
      <MediaGrid :items="historyItems" :progress-map="progressMap" empty-title="还没有观看记录" empty-description="开始播放影片后，可以在这里继续上次的进度。" />
    </section>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import MediaGrid from '@/components/shared/MediaGrid.vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'

const props = defineProps({
  profile: {
    type: Object,
    required: true
  },
  history: {
    type: Array,
    default: () => []
  }
})

const previewHistory = computed(() => props.history.slice(0, 3))
const historyItems = computed(() => previewHistory.value.map((item) => item.media))
const progressMap = computed(() =>
  previewHistory.value.reduce((accumulator, item) => {
    accumulator[item.mediaId] = item.progressPercent
    return accumulator
  }, {})
)
</script>

<style scoped>
.info-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 0 20px; }
.info-tile { min-width: 0; display: grid; align-content: start; gap: 8px; padding: 18px 0; border: 0; border-top: 1px solid #c8c7bf; border-radius: 0; background: transparent; }
.info-tile span { color: #62605a; font-size: 12px; }
.info-tile strong { color: #18191a; font: 600 15px/1.6 var(--font-mono,ui-monospace,monospace); overflow-wrap: anywhere; }
@media (max-width: 620px) { .info-grid { grid-template-columns: minmax(0,1fr); } }
</style>
