<template>
  <div class="comment-composer">
    <template v-if="isAuthenticated">
      <textarea
        v-model="content"
        class="comment-composer__input"
        aria-label="评论内容"
        placeholder="写下你的观后感…"
      ></textarea>
      <div class="comment-composer__footer">

        <button class="primary-button" type="button" :disabled="loading || !content.trim()" @click="submit">
          {{ loading ? '发布中...' : '发表评论' }}
        </button>
      </div>
    </template>
    <template v-else>
      <div class="empty-state empty-state--compact">
        <h3>登录后参与讨论</h3>

        <button class="primary-button" type="button" @click="$emit('login')">去登录</button>
      </div>
    </template>
  </div>
</template>

<script setup>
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
const content = defineModel({ type: String, default: '' })

function submit() {
  const value = content.value.trim()
  if (!value) {
    return
  }
  emit('submit', value)
}
</script>
