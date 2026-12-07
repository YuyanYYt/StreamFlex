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
          <strong>
            {{ profile.user.vipActive ? 'Pro 已开通' : '未开通' }}
            <RouterLink v-if="!profile.user.vipActive" to="/Flex/vip" class="overview-vip-link">了解 Pro ↗</RouterLink>
          </strong>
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
import { RouterLink } from 'vue-router'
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
.info-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 0 24px; border-bottom: 1px solid var(--line); }
.info-tile { min-width: 0; display: grid; align-content: start; gap: 6px; padding: 18px 0; border: 0; border-top: 1px solid var(--line); border-radius: 0; background: transparent; }
.info-tile:nth-child(-n+2) { border-top: 0; padding-top: 4px; }
.info-tile span { color: var(--muted); font: 600 11px/1.3 var(--font-mono); letter-spacing: 0.05em; text-transform: uppercase; }
.info-tile strong { display: flex; flex-wrap: wrap; align-items: baseline; gap: 10px; color: var(--ink); font: 600 15px/1.6 var(--font-mono,ui-monospace,monospace); overflow-wrap: anywhere; }
.overview-vip-link { font-size: 12px; color: var(--green-deep); text-decoration: underline; text-underline-offset: 3px; }
@media (max-width: 620px) {
  .info-grid { grid-template-columns: minmax(0,1fr); }
  .info-tile:nth-child(2) { border-top: 1px solid var(--line); padding-top: 18px; }
}
</style>
