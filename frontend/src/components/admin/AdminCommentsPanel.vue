<template>
  <section class="content-card admin-panel">
    <SectionHeader
      title="评论管理"
      description="支持按状态筛选评论，并执行隐藏、恢复或删除操作。"
    >
      <template #action>
        <button class="ghost-button" type="button" :disabled="adminStore.commentsLoading" @click="loadComments">
          {{ adminStore.commentsLoading ? '刷新中...' : '刷新评论' }}
        </button>
      </template>
    </SectionHeader>

    <div class="admin-toolbar admin-comments-panel__filters">
      <label class="admin-field">
        <span>搜索评论</span>
        <input v-model="filters.keyword" type="text" placeholder="内容标题 / 用户昵称 / 评论内容">
      </label>

      <label class="admin-field admin-comments-panel__status">
        <span>评论状态</span>
        <select v-model="filters.status">
          <option value="">全部</option>
          <option value="VISIBLE">仅可见</option>
          <option value="HIDDEN">仅隐藏</option>
        </select>
      </label>

      <div class="admin-toolbar__actions">
        <button class="ghost-button" type="button" @click="applyFilter">查询</button>
        <button class="ghost-button" type="button" @click="resetFilter">重置</button>
      </div>
    </div>

    <div v-if="adminStore.commentsLoading && !adminStore.commentsPage.items.length" class="page-status">正在加载评论列表...</div>

    <template v-else>
      <div class="admin-table">
        <article v-for="comment in adminStore.commentsPage.items" :key="comment.id" class="admin-table__row">
          <div class="admin-table__main">
            <h3>{{ comment.nickname }} · {{ comment.mediaTitle }}</h3>
            <p>{{ comment.content }}</p>
          </div>

          <div class="admin-table__meta">
            <span>{{ comment.likeCount }} 点赞</span>
            <span>{{ statusLabel(comment.status) }}</span>
            <span>{{ formatDateTime(comment.createdAt) }}</span>
          </div>

          <div class="admin-table__actions">
            <button
              class="ghost-button"
              type="button"
              :disabled="adminStore.updatingCommentIds.includes(comment.id)"
              @click="toggleCommentStatus(comment)"
            >
              {{ adminStore.updatingCommentIds.includes(comment.id)
                ? '处理中...'
                : comment.status === 'HIDDEN'
                  ? '恢复可见'
                  : '隐藏评论' }}
            </button>
            <button
              class="admin-danger-link"
              type="button"
              :disabled="adminStore.deletingCommentIds.includes(comment.id)"
              @click="removeComment(comment)"
            >
              {{ adminStore.deletingCommentIds.includes(comment.id) ? '删除中...' : '删除评论' }}
            </button>
          </div>
        </article>
      </div>

      <div v-if="!adminStore.commentsPage.items.length" class="empty-state empty-state--compact">
        <h3>当前没有匹配评论</h3>
        <p>评论区目前比较安静，或者你的筛选条件比较严格。</p>
      </div>

      <div class="admin-pagination">
        <span>第 {{ adminStore.commentsPage.page }} 页 · 共 {{ adminStore.commentsPage.total }} 条评论</span>
        <div class="admin-pagination__actions">
          <button class="ghost-button" type="button" :disabled="adminStore.commentsPage.page <= 1" @click="changePage(-1)">上一页</button>
          <button class="ghost-button" type="button" :disabled="!adminStore.commentsPage.hasMore" @click="changePage(1)">下一页</button>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup>
import { onMounted, reactive } from 'vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { useAdminStore } from '@/stores/admin'
import { useToastStore } from '@/stores/toast'

const adminStore = useAdminStore()
const toastStore = useToastStore()

const filters = reactive({
  keyword: '',
  status: '',
  page: 1
})

onMounted(() => {
  loadComments()
})

function loadComments() {
  return adminStore.fetchComments({
    keyword: filters.keyword || undefined,
    status: filters.status || undefined,
    page: filters.page,
    pageSize: 12
  }).catch(() => {
    toastStore.error('评论列表加载失败')
  })
}

function applyFilter() {
  filters.page = 1
  loadComments()
}

function resetFilter() {
  filters.keyword = ''
  filters.status = ''
  filters.page = 1
  loadComments()
}

function changePage(step) {
  filters.page = Math.max(1, filters.page + step)
  loadComments()
}

async function toggleCommentStatus(comment) {
  const nextStatus = comment.status === 'HIDDEN' ? 'VISIBLE' : 'HIDDEN'

  try {
    await adminStore.updateCommentStatus(comment.id, nextStatus)
    toastStore.success(nextStatus === 'HIDDEN' ? '评论已隐藏' : '评论已恢复可见')
    await Promise.allSettled([loadComments(), adminStore.fetchDashboard()])
  } catch (error) {
    toastStore.error(error.message || '评论状态更新失败')
  }
}

async function removeComment(comment) {
  const shouldDelete = window.confirm(`确定要删除来自 ${comment.nickname} 的这条评论吗？`)
  if (!shouldDelete) {
    return
  }

  try {
    await adminStore.deleteComment(comment.id)
    toastStore.success('评论已删除')
    await Promise.allSettled([loadComments(), adminStore.fetchDashboard()])
  } catch (error) {
    toastStore.error(error.message || '删除评论失败')
  }
}

function statusLabel(value) {
  return value === 'HIDDEN' ? '已隐藏' : '可见'
}

function formatDateTime(value) {
  if (!value) {
    return '刚刚'
  }
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  }).format(new Date(value))
}
</script>

<style scoped>
.admin-comments-panel__filters {
  flex-wrap: wrap;
}

.admin-comments-panel__status {
  max-width: 220px;
}
</style>
