<template>
  <aside class="profile-sidebar">
    <div class="profile-sidebar__identity">
      <div class="profile-sidebar__avatar">
        <img
          v-if="user?.avatarUrl"
          :src="user.avatarUrl"
          :alt="`${user?.nickname || '用户'}头像`"
        >
        <i v-else :class="user?.vipActive ? 'fa-solid fa-crown' : 'fa-regular fa-user'"></i>
      </div>

      <h2>{{ user?.nickname || '未登录用户' }}</h2>
      <p>{{ user?.email }}</p>
      <span class="status-pill" :class="{ 'status-pill--vip': user?.vipActive }">
        {{ vipStatusLabel }}
      </span>
    </div>

    <nav class="profile-sidebar__nav">
      <button
        v-for="item in items"
        :key="item.value"
        type="button"
        class="profile-sidebar__link"
        :class="{ 'profile-sidebar__link--active': activeTab === item.value }"
        @click="$emit('select', item.value)"
      >
        <i :class="item.icon"></i>
        {{ item.label }}
      </button>
    </nav>

    <div class="profile-sidebar__footer">
      <button
        class="profile-sidebar__logout"
        type="button"
        @click="$emit('logout')"
      >
        <i class="fa-solid fa-arrow-right-from-bracket"></i>
        退出登录
      </button>
      <p class="profile-sidebar__footer-note">退出后仍会保留你的收藏、评论和观看记录。</p>
    </div>
  </aside>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  user: {
    type: Object,
    default: null
  },
  activeTab: {
    type: String,
    default: 'overview'
  }
})

defineEmits(['select', 'logout'])

const items = [
  { value: 'overview', label: '账号总览', icon: 'fa-regular fa-id-card' },
  { value: 'edit', label: '编辑资料', icon: 'fa-regular fa-pen-to-square' },
  { value: 'favorites', label: '我的收藏', icon: 'fa-regular fa-bookmark' }
]

const vipStatusLabel = computed(() => {
  if (!props.user?.vipActive) {
    return '普通用户'
  }

  return props.user.vipExpireAt
    ? `Pro 生效中 · ${props.user.vipExpireAt} 到期`
    : 'Pro 生效中'
})
</script>
