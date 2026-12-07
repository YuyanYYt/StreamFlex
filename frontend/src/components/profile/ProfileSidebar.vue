<template>
  <div class="profile-sidebar">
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

    <nav class="profile-sidebar__nav" aria-label="个人档案">
      <button
        v-for="item in items"
        :key="item.value"
        type="button"
        class="profile-sidebar__link"
        :aria-current="activeTab === item.value ? 'page' : undefined"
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
  </div>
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

<style scoped>
.profile-sidebar { min-height: auto; position: static; padding: clamp(18px,2vw,26px); gap: 18px; background: #191a1d; color: #f3f1ec; border-radius: 6px; border: 1px solid #2c2e33; box-shadow: none; }
.profile-sidebar__identity { border-color: #36383c; }
.profile-sidebar__identity h2 { font-family: var(--font-display); font-size: 1.25rem; letter-spacing: -0.02em; }
.profile-sidebar__identity p { font: 11.5px/1.55 var(--font-mono,ui-monospace,monospace); color: #b8b8b1; overflow-wrap: anywhere; }
.profile-sidebar__avatar { background: #2c2e31; border: 1px solid #525450; border-radius: 50%; }
.profile-sidebar__identity .status-pill { align-self: flex-start; justify-self: start; color: #e1e3d9; border-color: #4f524b; background: rgba(255, 255, 255, 0.04); font-size: 10.5px; }
.profile-sidebar__identity .status-pill--vip { color: #4ade80; border-color: rgba(34, 197, 94, 0.4); background: rgba(34, 197, 94, 0.12); }
.profile-sidebar__nav { gap: 4px; }
.profile-sidebar__link { background: transparent; color: #c1c1b9; border: 1px solid transparent; border-radius: 4px; font-size: 13.5px; padding: 0.72rem 0.85rem; box-shadow: none; }
.profile-sidebar__link:is(:hover,:focus-visible) { color: #fff; border-color: #4a4c49; transform: none; }
.profile-sidebar__link--active { background: #f3f1ec; color: #16171a; }
.profile-sidebar__link--active:is(:hover,:focus-visible) { color: #16171a; }
.profile-sidebar__footer { padding-top: 12px; border-color: #36383c; }
.profile-sidebar__logout { background: none; color: #f3f1ec; border: 0; border-radius: 0; padding: 0; min-height: 32px; font-size: 13px; }
.profile-sidebar__logout:hover { background: none; box-shadow: none; color: #fca5a5; text-decoration: underline; transform: none; }
.profile-sidebar__footer-note { color: #9c9c95; font-size: 11px; }
@media (min-width: 520px) and (max-width: 960px) {
  .profile-sidebar { display: grid; grid-template-columns: 1fr 1fr; gap: 16px 24px; }
  .profile-sidebar__identity { border-bottom: 0; padding-bottom: 0; }
  .profile-sidebar__footer { grid-column: 1/-1; }
}
</style>
