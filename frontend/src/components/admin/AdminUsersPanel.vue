<template>
  <section class="content-card admin-panel">
    <SectionHeader
      title="用户管理"
      description="筛选会员、管理员和停用用户，并直接调整会员或停用状态。"
    >
      <template #action>
        <button class="ghost-button" type="button" :disabled="adminStore.usersLoading" @click="loadUsers">
          {{ adminStore.usersLoading ? '刷新中...' : '刷新用户' }}
        </button>
      </template>
    </SectionHeader>

    <div class="admin-toolbar admin-users-panel__filters">
      <label class="admin-field">
        <span>搜索用户</span>
        <input v-model="filters.keyword" type="text" placeholder="昵称 / 邮箱">
      </label>

      <label class="admin-field">
        <span>会员状态</span>
        <select v-model="filters.vip">
          <option value="">全部</option>
          <option value="true">仅会员</option>
          <option value="false">仅普通用户</option>
        </select>
      </label>

      <label class="admin-field">
        <span>角色</span>
        <select v-model="filters.admin">
          <option value="">全部</option>
          <option value="true">仅管理员</option>
          <option value="false">仅普通用户</option>
        </select>
      </label>

      <label class="admin-field">
        <span>账号状态</span>
        <select v-model="filters.disabled">
          <option value="">全部</option>
          <option value="false">正常</option>
          <option value="true">已停用</option>
        </select>
      </label>

      <div class="admin-toolbar__actions">
        <button class="ghost-button" type="button" @click="applyFilter">查询</button>
        <button class="ghost-button" type="button" @click="resetFilter">重置</button>
      </div>
    </div>

    <div v-if="adminStore.usersLoading && !adminStore.usersPage.items.length" class="page-status">正在加载用户列表...</div>

    <template v-else>
      <div class="admin-table">
        <article v-for="user in adminStore.usersPage.items" :key="user.id" class="admin-table__row admin-users-panel__row">
          <div class="admin-users-panel__identity">
            <span class="admin-users-panel__avatar" aria-hidden="true">{{ (user.nickname || '?').slice(0, 1) }}</span>
            <div class="admin-table__main">
              <h3>
                {{ user.nickname }}
                <span v-if="user.admin" class="status-pill status-pill--admin">管理员</span>
                <span v-if="user.disabled" class="status-pill status-pill--danger">已停用</span>
              </h3>
              <p>{{ user.email }}</p>
            </div>
          </div>

          <div class="admin-table__meta">
            <span>{{ user.favoritesCount }} 收藏</span>
            <span>{{ user.historyCount }} 记录</span>
            <span>{{ user.commentsCount }} 评论</span>
          </div>

          <div class="admin-table__actions">
            <span class="status-pill" :class="{ 'status-pill--vip': user.vipActive }">
              {{ user.vipActive ? '会员中' : '普通用户' }}
            </span>
            <button
              v-if="!user.admin"
              class="ghost-button"
              type="button"
              :disabled="adminStore.updatingVipIds.includes(user.id)"
              @click="toggleVip(user)"
            >
              {{ adminStore.updatingVipIds.includes(user.id)
                ? '处理中...'
                : user.vipActive
                  ? '取消会员'
                  : '开通会员' }}
            </button>
            <button
              class="ghost-button"
              type="button"
              :disabled="adminStore.updatingUserStatusIds.includes(user.id) || user.id === 'u-admin' || user.id === authStore.user?.id"
              @click="toggleDisabled(user)"
            >
              {{ adminStore.updatingUserStatusIds.includes(user.id)
                ? '处理中...'
                : user.disabled
                  ? '恢复账号'
                  : '停用账号' }}
            </button>
          </div>
        </article>
      </div>

      <div v-if="!adminStore.usersPage.items.length" class="empty-state empty-state--compact">
        <h3>没有匹配的用户</h3>
        <p>可以换个筛选条件再试试。</p>
      </div>

      <div class="admin-pagination">
        <span>第 {{ adminStore.usersPage.page }} 页 · 共 {{ adminStore.usersPage.total }} 位用户</span>
        <div class="admin-pagination__actions">
          <button class="ghost-button" type="button" :disabled="adminStore.usersPage.page <= 1" @click="changePage(-1)">上一页</button>
          <button class="ghost-button" type="button" :disabled="!adminStore.usersPage.hasMore" @click="changePage(1)">下一页</button>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup>
import { onMounted, reactive } from 'vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { REALTIME_EVENTS, debounceRefresh, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'
import { useAdminStore } from '@/stores/admin'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'

const adminStore = useAdminStore()
const authStore = useAuthStore()
const toastStore = useToastStore()

const filters = reactive({
  keyword: '',
  vip: '',
  admin: '',
  disabled: '',
  page: 1
})

onMounted(() => {
  loadUsers()
})

const refreshUsers = debounceRefresh(() => {
  Promise.allSettled([loadUsers(), adminStore.fetchDashboard()])
})

useRealtimeRefresh((event) => {
  if (event.type === REALTIME_EVENTS.USER_CHANGED) {
    refreshUsers()
  }
})

function loadUsers() {
  return adminStore.fetchUsers({
    keyword: filters.keyword || undefined,
    vip: filters.vip || undefined,
    admin: filters.admin || undefined,
    disabled: filters.disabled || undefined,
    page: filters.page,
    pageSize: 10
  }).catch(() => {
    toastStore.error('用户列表加载失败')
  })
}

function applyFilter() {
  filters.page = 1
  loadUsers()
}

function resetFilter() {
  filters.keyword = ''
  filters.vip = ''
  filters.admin = ''
  filters.disabled = ''
  filters.page = 1
  loadUsers()
}

function changePage(step) {
  filters.page = Math.max(1, filters.page + step)
  loadUsers()
}

async function toggleVip(user) {
  try {
    await adminStore.updateUserVip(user.id, !user.vipActive)
    toastStore.success(user.vipActive ? '已取消会员资格' : '已开通会员资格')
    await Promise.allSettled([loadUsers(), adminStore.fetchDashboard()])
  } catch (error) {
    toastStore.error(error.message || '会员状态更新失败')
  }
}

async function toggleDisabled(user) {
  const actionText = user.disabled ? '恢复' : '停用'
  const confirmed = window.confirm(`确定要${actionText} ${user.nickname} 吗？`)
  if (!confirmed) {
    return
  }

  try {
    await adminStore.updateUserStatus(user.id, !user.disabled)
    toastStore.success(user.disabled ? '账号已恢复' : '账号已停用')
    await Promise.allSettled([loadUsers(), adminStore.fetchDashboard()])
  } catch (error) {
    toastStore.error(error.message || '用户状态更新失败')
  }
}
</script>

<style scoped>
.admin-users-panel__filters {
  flex-wrap: wrap;
}
.admin-users-panel__identity {
  display: flex;
  align-items: center;
  gap: 0.85rem;
  min-width: 0;
}
.admin-users-panel__avatar {
  width: 2.35rem;
  height: 2.35rem;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 4px;
  background: var(--studio-dark);
  color: #f3f1ec;
  font: 700 0.85rem/1 var(--studio-mono);
}
.admin-users-panel__identity .admin-table__main {
  align-items: flex-start;
}
.admin-users-panel__identity h3 {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.45rem;
}
</style>
