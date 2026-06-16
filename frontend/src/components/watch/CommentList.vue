<template>
  <div class="comment-list">
    <article v-for="comment in comments" :key="comment.id" class="comment-item">
      <div class="comment-item__avatar">
        {{ comment.nickname.slice(0, 1) }}
      </div>
      <div class="comment-item__body">
        <div class="comment-item__header">
          <strong>{{ comment.nickname }}</strong>
          <span>{{ formatDate(comment.createdAt) }}</span>
        </div>
        <p>{{ comment.content }}</p>
        <div class="comment-item__footer">
          <button
            class="comment-action"
            type="button"
            :class="{ 'comment-action--active': comment.likedByMe }"
            :disabled="likingIds.includes(comment.id)"
            @click="handleLike(comment)"
          >
            <i :class="comment.likedByMe ? 'fa-solid fa-thumbs-up' : 'fa-regular fa-thumbs-up'"></i>
            {{ comment.likedByMe ? '已点赞' : '点赞' }} · {{ comment.likeCount }}
          </button>

          <button
            v-if="comment.ownedByCurrentUser"
            class="comment-action comment-action--danger"
            type="button"
            :disabled="deletingIds.includes(comment.id)"
            @click="$emit('delete', comment)"
          >
            <i class="fa-regular fa-trash-can"></i>
            {{ deletingIds.includes(comment.id) ? '删除中...' : '删除' }}
          </button>
        </div>
      </div>
    </article>
    <div v-if="!comments.length" class="empty-state empty-state--compact">
      <h3>还没有评论</h3>
      <p>第一条留言往往会开启一场有意思的讨论。</p>
    </div>
  </div>
</template>

<script setup>
const props = defineProps({
  comments: {
    type: Array,
    default: () => []
  },
  isAuthenticated: {
    type: Boolean,
    default: false
  },
  likingIds: {
    type: Array,
    default: () => []
  },
  deletingIds: {
    type: Array,
    default: () => []
  }
})

const emit = defineEmits(['toggle-like', 'delete', 'login'])

function formatDate(value) {
  return new Date(value).toLocaleString('zh-CN', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
}

function handleLike(comment) {
  if (!props.isAuthenticated) {
    emit('login')
    return
  }

  emit('toggle-like', comment)
}
</script>
