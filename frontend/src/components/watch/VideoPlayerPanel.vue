<template>
  <section v-if="detail" class="watch-panel">
    <div class="watch-player" :class="{ 'watch-player--locked': detail.locked }">
      <video
        v-if="!detail.locked"
        controls
        playsinline
        preload="metadata"
        :poster="detail.media.posterUrl"
        :src="detail.media.videoUrl"
        @play="$emit('play-started')"
        @loadedmetadata="$emit('progress', $event)"
        @timeupdate="$emit('progress', $event)"
        @pause="$emit('progress', $event)"
        @ended="$emit('progress', $event)"
      />

      <div v-else class="watch-player__locked">
        <img :src="detail.media.posterUrl" :alt="detail.media.title">
        <div class="watch-player__locked-card">
          <h3>该内容为会员专享</h3>
          <p>开通 Pro 后即可解锁高清视频与完整播放体验。</p>
          <button class="primary-button" type="button" @click="$emit('promote-vip')">
            去开通会员
          </button>
        </div>
      </div>
    </div>

    <div class="watch-panel__meta">
      <div>
        <p class="eyebrow">{{ detail.media.year }} · {{ detail.media.region }} · {{ detail.media.quality }}</p>
        <h1>{{ detail.media.title }}</h1>
        <p class="watch-panel__description">{{ detail.media.description }}</p>
        <div class="tag-row tag-row--light">
          <span v-for="tag in detail.media.tags" :key="tag" class="tag-chip tag-chip--light">#{{ tag }}</span>
        </div>
      </div>

      <div class="watch-panel__sidebar">
        <div class="watch-metric">
          <span>频道</span>
          <strong>{{ detail.creatorName }}</strong>
          <small>{{ detail.creatorFollowers }}</small>
        </div>
        <div class="watch-metric">
          <span>评论数</span>
          <strong>{{ detail.commentsCount }}</strong>
          <small>{{ detail.media.badge }}</small>
        </div>
        <div class="watch-metric">
          <span>播放量</span>
          <strong>{{ detail.media.viewCount }}</strong>
          <small>热度持续上升</small>
        </div>
        <button class="ghost-button" type="button" @click="$emit('toggle-favorite')">
          <i :class="detail.favorited ? 'fa-solid fa-bookmark' : 'fa-regular fa-bookmark'"></i>
          {{ detail.favorited ? '已收藏' : '收藏' }}
        </button>
      </div>
    </div>
  </section>
</template>

<script setup>
defineProps({
  detail: {
    type: Object,
    default: null
  }
})

defineEmits(['toggle-favorite', 'promote-vip', 'progress', 'play-started'])
</script>
