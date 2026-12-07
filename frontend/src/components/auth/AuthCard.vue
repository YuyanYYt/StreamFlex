<template>
  <main class="account-entry">
    <aside class="account-print">
      <RouterLink to="/Flex" class="entry-brand" aria-label="StreamFlex 首页"><span aria-hidden="true">&gt;</span> StreamFlex<i aria-hidden="true"></i></RouterLink>
      <SplitLens right-title="Archive." right-caption="个人片库" right-preset="片库" />
    </aside>
    <section class="account-form-panel">
      <header class="auth-card__header">
        <span class="entry-label">{{ mode === 'login' ? 'Member access' : 'Membership' }}</span>
        <h1>{{ mode === 'login' ? '登录观影空间' : '创建观影账号' }}</h1>
        <p>{{ mode === 'login' ? '同步你的收藏、评论与观看进度。' : '注册后即可收藏影片、发表评论和保存观看进度。' }}</p>
      </header>
      <form class="auth-form" @submit.prevent="submit">
        <label v-if="mode === 'register'" class="auth-form__field">
          <span>昵称</span>
          <input
            v-model="form.nickname"
            type="text"
            autocomplete="nickname"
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
          <span>手机号 <small>（选填）</small></span>
          <input
            v-model="form.phone"
            type="tel"
            autocomplete="tel"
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

        <p v-if="localError || error" class="form-error" role="alert">{{ localError || error }}</p>

        <button class="primary-button primary-button--wide" type="submit" :disabled="loading">
          {{ loading ? '提交中...' : mode === 'login' ? '立即登录' : '立即注册' }}
        </button>
      </form>

      <footer class="auth-card__footer">
        <p v-if="mode === 'login'">
          还没有账号？
          <RouterLink :to="{ name: 'register', query: { redirect: route.query.redirect } }">去注册</RouterLink>
        </p>
        <p v-else>
          已有账号？
          <RouterLink :to="{ name: 'login', query: { redirect: route.query.redirect } }">去登录</RouterLink>
        </p>

        <details v-if="mode === 'login'" class="entry-demo">
          <summary>查看体验账号</summary>
          <div class="entry-demo__body">
            <p>explorer@streamflex.dev<br>StreamFlex123!</p>
            <button type="button" class="ghost-button entry-demo__fill" @click="fillDemo">一键填入</button>
          </div>
        </details>

        <p v-if="mode === 'login'" class="auth-card__demo-tip">
          管理员请前往
          <RouterLink to="/Flex/admin/login">后台独立入口</RouterLink>
        </p>

      </footer>
    </section>
  </main>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import SplitLens from '@/components/gallery/SplitLens.vue'

const route = useRoute()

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

function fillDemo() {
  form.email = 'explorer@streamflex.dev'
  form.password = 'StreamFlex123!'
  localError.value = ''
}
</script>

<style scoped>
.account-entry {
  display: grid; grid-template-columns: 1fr minmax(325px,.94fr); min-height: 100svh;
  background: #f3f1ec; color: #111214;
}
.account-print {
  position: relative; isolation: isolate; min-height: 100%; overflow: hidden; display: grid; align-content: center;
  padding: clamp(20px,3vw,50px); color: #f3f1ec; background: #16171a;
}
.account-print::before {
  content: ''; position: absolute; z-index: -1; inset: 0; opacity: .35;
  background-image: radial-gradient(circle,#f9f8ed47 .75px,transparent 1px); background-size: 9px 9px;
  mask-image: linear-gradient(145deg,transparent 10%,black 80%);
}
.account-print { gap: 15px; padding-top: 100px; }
.account-print :deep(.split-control-strip) { background: transparent; border: 0; }
.entry-brand { position: absolute; top: clamp(22px,4vw,55px); left: clamp(20px,4vw,66px); color: #faf9f6; font: 650 17px/1.4 var(--font-mono,ui-monospace,monospace); }
.entry-brand span { opacity: .55; }
.entry-brand i { display: inline-block; width: 7px; height: 14px; margin-left: 4px; background: #22c55e; }
.account-form-panel { width: min(100%,560px); align-self: center; justify-self: center; padding: 50px clamp(24px,4vw,58px); box-sizing: border-box; }
.auth-card__header { margin: 0 0 28px; }
.entry-label { display: inline-flex; align-items: center; gap: 9px; font: 600 11px/1.3 var(--font-mono,ui-monospace,monospace); text-transform: uppercase; letter-spacing: .12em; }
.entry-label::before { content: ''; width: 6px; height: 6px; border-radius: 50%; background: #168343; }
.auth-card__header h1 { margin: 11px 0 10px; font-family: var(--font-display); font-size: clamp(32px,3.6vw,50px); font-weight: 700; letter-spacing: -.045em; line-height: 1.12; }
.auth-card__header p, .auth-card__footer p { margin: 0; color: #62605a; font-size: 14px; line-height: 1.6; }
.auth-form { gap: 15px; }
.auth-form__field span { color: #242420; font-size: 13px; }
.auth-form__field small { font-weight: 450; color: #62605a; }
.auth-form__field input { width: 100%; box-sizing: border-box; padding: 11px 12px; border: 1px solid #b9b8ae; border-radius: 4px; background: #faf9f6; color: #111214; }
.auth-form__field input:focus { outline: none; border-color: #168343; box-shadow: 0 0 0 2px rgba(22, 131, 67, 0.16); }
.auth-form .primary-button { margin-top: 5px; border-radius: 4px; min-height: 2.95rem; }
.auth-card__footer { display: grid; gap: 12px; padding-top: 18px; border-top: 1px solid #cac8be; margin-top: 20px; }
.auth-card__footer a { color: #111214; text-decoration: underline; text-underline-offset: 3px; }
.entry-demo { font-size: 12px; color: #53544f; }
.entry-demo summary { cursor: pointer; font-weight: 600; }
.entry-demo__body { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 8px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 4px; background: #faf9f6; }
.entry-demo p { font: 12px/1.6 var(--font-mono,ui-monospace,monospace); margin: 0; }
.entry-demo__fill { min-height: 30px; padding: 4px 10px; font-size: 12px; border-radius: 4px; }
.form-error { padding: 9px 12px; border-left: 3px solid var(--danger); border-radius: 0 4px 4px 0; background: rgba(163, 63, 54, 0.08); }
@media (max-width: 1160px) { .account-form-panel { width: 100%; box-sizing: border-box; max-width: 495px; } }
@media (max-width: 710px) {
  .account-entry { grid-template-columns: minmax(0,1fr); align-content: start; }
  .account-print { min-height: 0; gap: 8px; padding: 54px 20px 18px; }
  .account-print :deep(.split-lens-frame) { min-height: 176px; }
  .account-print :deep(.lens-handle) { width: 31px; height: 31px; }
  .entry-brand { top: 14px; }
  .account-form-panel { padding: 28px 22px 70px; }
}
</style>
