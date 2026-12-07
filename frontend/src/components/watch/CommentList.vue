<template>
  <div class="comment-list">
    <article v-for="thread in threads" :key="thread.id" class="comment-item">
      <div class="comment-item__avatar">
        {{ (thread.nickname || '?').slice(0, 1) }}
      </div>
      <div class="comment-item__body">
        <div class="comment-item__header">
          <strong>{{ thread.nickname }}</strong>
          <span>{{ formatDate(thread.createdAt) }}</span>
        </div>
        <p>{{ thread.content }}</p>
        <div class="comment-item__footer">
          <div class="comment-item__actions">
            <button
              class="comment-action"
              type="button"
              :class="{ 'comment-action--active': thread.likedByMe }"
              :disabled="likingIds.includes(thread.id)"
              @click="handleLike(thread)"
            >
              <i :class="thread.likedByMe ? 'fa-solid fa-thumbs-up' : 'fa-regular fa-thumbs-up'"></i>
              {{ thread.likedByMe ? '已点赞' : '点赞' }} · {{ thread.likeCount }}
            </button>
            <button
              class="comment-action"
              type="button"
              :data-testid="`comment-reply-${thread.id}`"
              @click="startReply(thread)"
            >
              <i class="fa-regular fa-comment"></i>
              回复{{ thread.replies.length ? ` · ${thread.replies.length}` : '' }}
            </button>
          </div>

          <button
            v-if="thread.ownedByCurrentUser"
            class="comment-action comment-action--danger"
            type="button"
            :disabled="deletingIds.includes(thread.id)"
            @click="$emit('delete', thread)"
          >
            <i class="fa-regular fa-trash-can"></i>
            {{ deletingIds.includes(thread.id) ? '删除中...' : '删除' }}
          </button>
        </div>

        <div v-if="thread.replies.length" class="comment-replies">
          <article v-for="reply in thread.replies" :key="reply.id" class="comment-reply">
            <div class="comment-item__header">
              <strong>{{ reply.nickname }}</strong>
              <span>{{ formatDate(reply.createdAt) }}</span>
            </div>
            <p>
              <span v-if="reply.replyToNickname" class="comment-reply__target">回复 @{{ reply.replyToNickname }}：</span>{{ reply.content }}
            </p>
            <div class="comment-item__footer">
              <div class="comment-item__actions">
                <button
                  class="comment-action"
                  type="button"
                  :class="{ 'comment-action--active': reply.likedByMe }"
                  :disabled="likingIds.includes(reply.id)"
                  @click="handleLike(reply)"
                >
                  <i :class="reply.likedByMe ? 'fa-solid fa-thumbs-up' : 'fa-regular fa-thumbs-up'"></i>
                  {{ reply.likeCount }}
                </button>
                <button class="comment-action" type="button" @click="startReply(reply)">
                  <i class="fa-regular fa-comment"></i>
                  回复
                </button>
              </div>
              <button
                v-if="reply.ownedByCurrentUser"
                class="comment-action comment-action--danger"
                type="button"
                :disabled="deletingIds.includes(reply.id)"
                @click="$emit('delete', reply)"
              >
                <i class="fa-regular fa-trash-can"></i>
                {{ deletingIds.includes(reply.id) ? '删除中...' : '删除' }}
              </button>
            </div>
          </article>
        </div>

        <form
          v-if="replyTarget && replyThreadId === thread.id"
          class="comment-reply-composer"
          @submit.prevent="submitReply"
        >
          <textarea
            ref="replyInput"
            v-model="replyDraft"
            class="comment-composer__input comment-reply-composer__input"
            data-testid="comment-reply-input"
            maxlength="400"
            :aria-label="`回复 @${replyTarget.nickname || '用户'}`"
            :placeholder="`回复 @${replyTarget.nickname || '用户'}`"
            @keydown.meta.enter.prevent="submitReply"
            @keydown.ctrl.enter.prevent="submitReply"
          ></textarea>
          <div class="comment-composer__footer">
            <button class="ghost-button" type="button" @click="cancelReply">取消</button>
            <button
              class="primary-button"
              type="submit"
              data-testid="comment-reply-submit"
              :disabled="replying || !replyDraft.trim()"
            >
              {{ replying ? '发布中...' : '发布回复' }}
            </button>
          </div>
        </form>
      </div>
    </article>
    <div v-if="!threads.length" class="empty-state empty-state--compact">
      <h3>还没有评论</h3>
      <p>成为第一位留下观影记录的观众。</p>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'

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
  },
  replying: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['toggle-like', 'delete', 'login', 'reply'])
const replyTarget = ref(null)
const replyThreadId = ref('')
const replyDraft = ref('')
const replyInput = ref(null)

// The API returns one flat, already sorted list; replies hang under their root in time order.
const threads = computed(() => {
  const repliesByRoot = new Map()
  props.comments
    .filter((comment) => comment.parentId)
    .forEach((reply) => {
      const replies = repliesByRoot.get(reply.parentId) ?? []
      replies.push(reply)
      repliesByRoot.set(reply.parentId, replies)
    })
  return props.comments
    .filter((comment) => !comment.parentId)
    .map((root) => ({
      ...root,
      replies: (repliesByRoot.get(root.id) ?? [])
        .slice()
        .sort((left, right) => new Date(left.createdAt) - new Date(right.createdAt))
    }))
})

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

async function startReply(comment) {
  if (!props.isAuthenticated) {
    emit('login')
    return
  }
  replyTarget.value = comment
  replyThreadId.value = comment.parentId || comment.id
  replyDraft.value = ''
  await nextTick()
  const input = Array.isArray(replyInput.value) ? replyInput.value[0] : replyInput.value
  input?.focus()
}

function cancelReply() {
  replyTarget.value = null
  replyThreadId.value = ''
  replyDraft.value = ''
}

function submitReply() {
  const content = replyDraft.value.trim()
  if (!content || !replyTarget.value) {
    return
  }
  emit('reply', {
    parentId: replyTarget.value.id,
    content,
    done: cancelReply
  })
}
</script>

<style scoped>
.comment-item__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.comment-replies {
  display: grid;
  gap: 0.75rem;
  margin-top: 0.85rem;
  padding: 0.85rem 1rem;
  border-left: 2px solid var(--line-strong);
  border-radius: 0 6px 6px 0;
  background: var(--paper-elevated);
}

.comment-reply + .comment-reply {
  padding-top: 0.75rem;
  border-top: 1px dashed var(--line);
}

.comment-reply p {
  margin: 0.35rem 0 0.55rem;
  line-height: 1.68;
}

.comment-reply__target {
  color: var(--green-deep);
  font-weight: 650;
}

.comment-reply .comment-action {
  min-height: 1.9rem;
  padding: 0.28rem 0.65rem;
  font-size: 0.73rem;
}

.comment-reply-composer {
  margin-top: 0.9rem;
}

.comment-reply-composer__input {
  min-height: 84px;
}

.comment-reply-composer .comment-composer__footer {
  justify-content: flex-end;
}
</style>
