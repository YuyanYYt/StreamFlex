<template>
  <main class="studio-access">
    <section class="studio-access__print" aria-label="StreamFlex Studio">
      <RouterLink to="/Flex" class="studio-brand" aria-label="返回 StreamFlex 首页">
        <span aria-hidden="true">&gt;</span> StreamFlex<i aria-hidden="true"></i>
      </RouterLink>
      <div class="studio-access__lens">
        <SplitLens right-title="Studio." right-caption="运营工作台" right-preset="工作台" />
      </div>
    </section>

    <section class="studio-access__desk">
      <div class="studio-access__card">
        <span class="studio-access__kicker">Studio access</span>
        <h1>管理员登录</h1>
        <p class="studio-access__hint">使用管理员邮箱进入 StreamFlex 运营后台，与前台用户会话独立隔离。</p>

        <form class="admin-access__form" @submit.prevent="submit">
          <label class="admin-access__field">
            <span>管理员邮箱</span>
            <input
              v-model="form.email"
              type="email"
              placeholder="admin@streamflex.dev"
              autocomplete="email"
              required
            >
          </label>

          <label class="admin-access__field">
            <span>管理员密码</span>
            <input
              v-model="form.password"
              type="password"
              placeholder="请输入管理员密码"
              autocomplete="current-password"
              minlength="8"
              maxlength="32"
              required
            >
          </label>

          <p v-if="authStore.error" class="form-error" role="alert">{{ authStore.error }}</p>

          <button class="primary-button primary-button--wide" type="submit" :disabled="authStore.loading">
            {{ authStore.loading ? '登录中...' : '进入后台' }}
          </button>
        </form>

        <details class="studio-access__demo">
          <summary>查看演示管理员账号</summary>
          <div class="studio-access__demo-body">
            <p>admin@streamflex.dev<br>StreamFlexAdmin123!</p>
            <button type="button" class="ghost-button studio-access__demo-fill" @click="fillAdminDemo">一键填入</button>
          </div>
        </details>

        <nav class="studio-access__links" aria-label="其他入口">
          <RouterLink to="/Flex/login">普通用户登录</RouterLink>
          <RouterLink to="/Flex">返回前台 ↗</RouterLink>
        </nav>
      </div>
    </section>
  </main>
</template>

<script setup>
import { onMounted, reactive } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import SplitLens from '@/components/gallery/SplitLens.vue'
import '@/components/admin/studio.css'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const form = reactive({
  email: '',
  password: ''
})

function resolveAdminRedirect() {
  const raw = route.query.redirect?.toString() || ''
  return raw.startsWith('/Flex/admin') && raw !== '/Flex/admin/login' ? raw : '/Flex/admin'
}

onMounted(async () => {
  authStore.clearError()
  await authStore.initialize('admin')

  if (authStore.isAdmin) {
    router.replace(resolveAdminRedirect())
  }
})

async function submit() {
  authStore.clearError()

  try {
    const data = await authStore.login({
      email: form.email.trim(),
      password: form.password
    }, { requireAdmin: true })
    if (!data) return

    router.replace(resolveAdminRedirect())
  } catch (error) {
    // Store already exposes a user-facing error message.
  }
}

function fillAdminDemo() {
  form.email = 'admin@streamflex.dev'
  form.password = 'StreamFlexAdmin123!'
  authStore.clearError()
}
</script>
