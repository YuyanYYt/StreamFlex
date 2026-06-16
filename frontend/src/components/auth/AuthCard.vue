<template>
  <section class="auth-page">
    <div class="auth-page__glow auth-page__glow--one"></div>
    <div class="auth-page__glow auth-page__glow--two"></div>

    <div class="auth-card">
      <RouterLink to="/Flex" class="brand-link">
        <span class="brand-link__icon">
          <i class="fa-solid fa-play"></i>
        </span>
        <span class="brand-link__name">StreamFlex</span>
      </RouterLink>

      <header class="auth-card__header">
        <span class="page-hero__badge">{{ mode === 'login' ? '欢迎回来' : '创建账号' }}</span>
        <h1>{{ mode === 'login' ? '登录你的观影空间' : '创建你的观影账号' }}</h1>
        <p>
          {{
            mode === 'login'
              ? '同步收藏、评论和观看进度。'
              : '先创建一个基础账号，后续接数据库也能平滑迁移。'
          }}
        </p>
      </header>

      <form class="auth-form" @submit.prevent="submit">
        <label v-if="mode === 'register'" class="auth-form__field">
          <span>昵称</span>
          <input
            v-model="form.nickname"
            type="text"
            placeholder="例如：探索者 07"
            minlength="2"
            maxlength="24"
            required
          >
        </label>

        <label class="auth-form__field">
          <span>邮箱</span>
          <input
            v-model="form.email"
            type="email"
            placeholder="you@example.com"
            autocomplete="email"
            required
          >
        </label>

        <label v-if="mode === 'register'" class="auth-form__field">
          <span>手机号</span>
          <input
            v-model="form.phone"
            type="tel"
            placeholder="13800138000"
            inputmode="numeric"
          >
        </label>

        <label class="auth-form__field">
          <span>密码</span>
          <input
            v-model="form.password"
            type="password"
            placeholder="至少 8 位"
            :autocomplete="mode === 'register' ? 'new-password' : 'current-password'"
            minlength="8"
            maxlength="32"
            required
          >
        </label>

        <label v-if="mode === 'register'" class="auth-form__field">
          <span>确认密码</span>
          <input
            v-model="form.confirmPassword"
            type="password"
            placeholder="再次输入密码"
            autocomplete="new-password"
            minlength="8"
            maxlength="32"
            required
          >
        </label>

        <p v-if="localError || error" class="form-error">{{ localError || error }}</p>

        <button class="primary-button primary-button--wide" type="submit" :disabled="loading">
          {{ loading ? '提交中...' : mode === 'login' ? '立即登录' : '立即注册' }}
        </button>
      </form>

      <footer class="auth-card__footer">
        <p v-if="mode === 'login'">
          还没有账号？
          <RouterLink to="/Flex/register">去注册</RouterLink>
        </p>
        <p v-else>
          已有账号？
          <RouterLink to="/Flex/login">去登录</RouterLink>
        </p>

        <p class="auth-card__demo-tip">体验账号：explorer@streamflex.dev / StreamFlex123!</p>

        <p v-if="mode === 'login'" class="auth-card__demo-tip">
          管理员请前往
          <RouterLink to="/Flex/admin/login">后台独立入口</RouterLink>
        </p>

        <p v-if="mode === 'register'" class="auth-card__demo-tip">
          注册后会自动登录；当前版本使用内存数据，重启后会重置新注册账号。
        </p>
      </footer>
    </div>
  </section>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'

const props = defineProps({
  mode: {
    type: String,
    default: 'login'
  },
  loading: {
    type: Boolean,
    default: false
  },
  error: {
    type: String,
    default: ''
  }
})

const emit = defineEmits(['submit'])
const localError = ref('')
const form = reactive({
  nickname: '',
  email: '',
  phone: '',
  password: '',
  confirmPassword: ''
})

function submit() {
  localError.value = ''
  const nickname = form.nickname.trim()
  const email = form.email.trim()
  const phone = form.phone.trim()

  if (!email) {
    localError.value = '请输入邮箱'
    return
  }

  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    localError.value = '请输入正确的邮箱地址'
    return
  }

  if (!form.password) {
    localError.value = '请输入密码'
    return
  }

  if (form.password.length < 8 || form.password.length > 32) {
    localError.value = '密码长度需要在 8 到 32 位之间'
    return
  }

  if (props.mode === 'register') {
    if (!nickname) {
      localError.value = '请输入昵称'
      return
    }

    if (nickname.length < 2 || nickname.length > 24) {
      localError.value = '昵称长度需要在 2 到 24 个字符之间'
      return
    }

    if (phone && !/^1\d{10}$/.test(phone)) {
      localError.value = '请输入 11 位手机号'
      return
    }
  }

  if (props.mode === 'register' && form.password !== form.confirmPassword) {
    localError.value = '两次输入的密码不一致'
    return
  }

  emit('submit', {
    nickname,
    email,
    phone: phone || null,
    password: form.password
  })
}
</script>
