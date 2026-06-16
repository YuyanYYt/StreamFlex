<template>
  <section class="admin-access">
    <div class="admin-access__orb admin-access__orb--one"></div>
    <div class="admin-access__orb admin-access__orb--two"></div>

    <div class="admin-access__panel">
      <div class="admin-access__aside">
        <RouterLink to="/Flex" class="brand-link brand-link--light">
          <span class="brand-link__icon">
            <i class="fa-solid fa-play"></i>
          </span>
          <span class="brand-link__name">StreamFlex Studio</span>
        </RouterLink>

        <span class="admin-access__badge">后台独立入口</span>
        <h1>管理员工作台</h1>
        <p>
          这里是专门给内容运营和审核使用的入口，不再和普通用户共用登录卡片与页面结构。
        </p>

        <div class="admin-access__highlights">
          <div class="admin-access__highlight">
            <strong>上传与发布</strong>
            <span>管理视频、封面、状态以及发布时间节奏。</span>
          </div>
          <div class="admin-access__highlight">
            <strong>数据分析</strong>
            <span>查看播放趋势、完播率、收藏和评论表现。</span>
          </div>
          <div class="admin-access__highlight">
            <strong>审核处置</strong>
            <span>管理评论可见性、用户状态和后台运营动作。</span>
          </div>
        </div>
      </div>

      <div class="admin-access__card">
        <p class="admin-access__eyebrow">管理员身份验证</p>
        <h2>登录 StreamFlex 后台</h2>
        <p class="admin-access__description">
          请输入管理员邮箱和密码。普通用户请从前台登录页进入。
        </p>

        <div v-if="authStore.isAuthenticated && !authStore.isAdmin" class="admin-access__session-tip">
          当前已登录普通账号 {{ authStore.user?.email }}，管理员登录后会覆盖当前会话。
        </div>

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

          <p v-if="authStore.error" class="form-error">{{ authStore.error }}</p>

          <button class="primary-button primary-button--wide" type="submit" :disabled="authStore.loading">
            {{ authStore.loading ? '登录中...' : '进入后台' }}
          </button>
        </form>

        <div class="admin-access__footer">
          <p>演示账号：admin@streamflex.dev / StreamFlexAdmin123!</p>
          <div class="admin-access__links">
            <RouterLink to="/Flex/login">普通用户登录</RouterLink>
            <RouterLink to="/Flex">返回前台</RouterLink>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const form = reactive({
  email: '',
  password: ''
})

onMounted(async () => {
  authStore.clearError()
  await authStore.initialize()

  if (authStore.isAdmin) {
    router.replace(route.query.redirect?.toString() || '/Flex/admin')
  }
})

async function submit() {
  authStore.clearError()

  try {
    const data = await authStore.login({
      email: form.email.trim(),
      password: form.password
    })

    if (!data.user?.admin) {
      authStore.logout()
      authStore.setError('这个入口仅支持管理员账号登录')
      return
    }

    router.replace(route.query.redirect?.toString() || '/Flex/admin')
  } catch (error) {
    // Store already exposes a user-facing error message.
  }
}
</script>
