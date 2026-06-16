<template>
  <div class="profile-overview">
    <section class="content-card profile-overview__summary-card">
      <SectionHeader title="基础信息" description="查看账号资料、会员状态和近期互动数据。" />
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
        description="这里会显示最近保存过进度的内容。"
        action-label="查看更多"
        action-to="/Flex/history"
      />
      <MediaGrid :items="historyItems" :progress-map="progressMap" />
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
