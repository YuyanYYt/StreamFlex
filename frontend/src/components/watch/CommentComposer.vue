<template>
  <div class="comment-composer">
    <template v-if="isAuthenticated">
      <textarea
        v-model="content"
        class="comment-composer__input"
        placeholder="分享一下你的观后感..."
      ></textarea>
      <div class="comment-composer__footer">
        <span class="comment-composer__hint">理性交流会让讨论区更精彩</span>
        <button class="primary-button" type="button" :disabled="loading || !content.trim()" @click="submit">
          {{ loading ? '发布中...' : '发表评论' }}
        </button>
      </div>
    </template>
    <template v-else>
      <div class="empty-state empty-state--compact">
        <h3>登录后参与讨论</h3>
        <p>收藏、评论和观看进度都会同步到你的账号。</p>
        <button class="primary-button" type="button" @click="$emit('login')">去登录</button>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref } from 'vue'

defineProps({
  isAuthenticated: {
    type: Boolean,
    default: false
  },
  loading: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['submit', 'login'])
const content = ref('')

function submit() {
  const value = content.value.trim()
  if (!value) {
    return
  }
  emit('submit', value)
  content.value = ''
}
</script>
