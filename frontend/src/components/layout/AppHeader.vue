<template>
  <header ref="header" class="morph-header">
    <div class="h-pill-shadow"></div>
    <div class="h-shell">
      <div class="h-bar-line"></div><div class="h-pill-ring"></div>
      <div class="h-content-row">
        <RouterLink to="/Flex" class="nav-brand" aria-label="StreamFlex 首页">
          <span class="brand-prompt">&gt;</span><span class="brand-name">StreamFlex</span><span class="brand-cursor"></span>
        </RouterLink>
        <div class="header-center-slot">
          <div class="header-ticker" id="h-ticker" aria-hidden="true">
            <div class="ticker-track"><template v-for="i in 4" :key="i"><span>StreamFlex — Moving Image Archive</span><span class="ticker-sep">//</span><span>Cinema in motion · 电影与剧集</span><span class="ticker-sep">//</span></template></div>
          </div>
          <nav class="nav-links" id="h-links" aria-label="主导航">
            <RouterLink v-for="item in links" :key="item.name" :to="{ name: item.name }" :class="{ active: route.name === item.name }">{{ en ? item.en : item.zh }}</RouterLink>
          </nav>
        </div>
        <div class="nav-right">
          <button type="button" class="lang-toggle" aria-label="切换展厅中英文" @click="toggleLang"><span class="lang-opt" :class="{ 'is-active': en }">EN</span><span class="lang-sep">/</span><span class="lang-opt" :class="{ 'is-active': !en }">CN</span></button>
          <span class="clock">{{ time }}</span>
          <RouterLink
            v-if="auth.isAuthenticated"
            to="/Flex/profile"
            class="head-member-pill"
            :class="{ 'is-vip': auth.isVip }"
            :aria-label="`前往 ${auth.user?.nickname || '个人中心'}`"
          >
            <span class="head-member-dot" aria-hidden="true"></span>
            <span class="head-member-name">{{ auth.user?.nickname || '档案' }}</span>
            <small v-if="auth.isVip">PRO</small>
          </RouterLink>
          <button type="button" class="menu-btn head-search" aria-label="搜索影片" @click="open(true)"><i class="fa-solid fa-magnifying-glass"></i></button>
          <button class="menu-btn" type="button" aria-haspopup="dialog" :aria-expanded="opened" @click="open(false)">MENU</button>
        </div>
      </div>
    </div>
  </header>
  <Teleport to="body">
    <dialog ref="drawer" class="menu-drawer-backdrop" :class="{ 'is-open': opened }" aria-labelledby="directory-name" @close="opened = false" @click.self="close">
      <div class="menu-drawer-panel">
        <div class="md-top"><span id="directory-name">&gt; StreamFlex // {{ en ? 'GLOBAL COMMAND DIRECTORY' : '站点目录' }}</span><button class="md-close" type="button" @click="close">CLOSE ✕</button></div>
        <div class="md-grid">
          <nav class="md-nav-list" aria-label="站点目录">
            <RouterLink v-for="(item,i) in links" :key="item.name" class="md-nav-item" :class="{ active: route.name === item.name }" :to="{ name: item.name }" @click="close">
              <span class="md-nav-left"><span class="md-idx">0{{ i + 1 }}</span><span class="md-title">{{ item.en }}</span></span><span class="md-desc">{{ item.zh }} ↗</span>
            </RouterLink>
          </nav>
          <div class="md-meta-box">
            <div class="md-meta-row">
              <small>SEARCH // 检索片库</small>
              <AppSearch v-model="keyword" variant="dark" suggest placeholder="搜索电影、剧集、关键词…" @submit="submitSearch" />
            </div>
            <div class="md-meta-row">
              <small>ACCOUNT // 访客状态</small>
              <div class="md-account-line">
                <p>{{ auth.user?.nickname || (en ? 'Guest' : '访客') }} · {{ time }}</p>
                <span class="md-status-tag" :class="{ 'is-vip': auth.isVip }">{{ accountBadge }}</span>
              </div>
            </div>
            <div class="md-actions">
              <RouterLink class="md-chip" :to="auth.isAuthenticated ? '/Flex/profile' : { name: 'login', query: { redirect: route.fullPath } }" @click="close">{{ auth.isAuthenticated ? '个人中心' : '登录 / 注册' }} ↗</RouterLink>
              <RouterLink class="md-chip" to="/Flex/about" @click="close">观影指南 ↗</RouterLink>
              <RouterLink class="md-chip" to="/Flex/history" @click="close">观看记录 ↗</RouterLink>
              <RouterLink class="md-chip" to="/Flex/admin" @click="close">管理端 ↗</RouterLink>
              <button v-if="auth.isAuthenticated" type="button" class="md-chip md-chip--ghost" @click="logoutAndClose">退出登录</button>
            </div>
          </div>
        </div>
      </div>
    </dialog>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { mountNavigation } from '@/components/gallery/originalNavigation'
import { language } from '@/components/gallery/language'
import AppSearch from './AppSearch.vue'
import { useAuthStore } from '@/stores/auth'
import { useProfileStore } from '@/stores/profile'
const auth = useAuthStore()
const profileStore = useProfileStore(), route = useRoute(), router = useRouter()
const header = ref(null), drawer = ref(null), opened = ref(false)
const en = computed(() => language.value === 'en')
const keyword = ref(route.query.keyword?.toString() || '')
const accountBadge = computed(() => {
  if (!auth.isAuthenticated) return 'GUEST'
  return auth.isVip ? 'PRO' : 'MEMBER'
})
const links = [
  { name: 'home', en: 'Home', zh: '首页' }, { name: 'movies', en: 'Films', zh: '电影' },
  { name: 'series', en: 'Series', zh: '剧集' }, { name: 'hotlist', en: 'Charts', zh: '热榜' },
  { name: 'optical-lab', en: 'Lab', zh: '实验室' }, { name: 'vip', en: 'Members', zh: '会员' }
]
const formatter = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Shanghai', timeStyle: 'medium' })
const time = ref(formatter.format(Date.now()))
let timer, dispose
function mountHeader() {
  dispose?.()
  if (header.value) dispose = mountNavigation(header.value, route.name === 'home' ? 'morph' : 'pill')
}
onMounted(() => {
  mountHeader()
  timer = setInterval(() => { time.value = formatter.format(Date.now()) }, 1000)
})
watch([() => route.name === 'home', en], mountHeader, { flush: 'post' })
watch(() => route.fullPath, () => { keyword.value = route.query.keyword?.toString() || ''; close() })
onBeforeUnmount(() => { dispose?.(); clearInterval(timer); close() })
function toggleLang() { language.value = en.value ? 'zh' : 'en' }
async function open(search) {
  drawer.value.showModal()
  opened.value = true
  if (search) { await nextTick(); drawer.value?.querySelector('input')?.focus() }
}
function close() { if (drawer.value?.open) drawer.value.close() }
function submitSearch(value) { close(); router.push({ name: 'search', query: value ? { keyword: value } : {} }) }
function logoutAndClose() { profileStore.reset(); auth.logout(); close(); if (route.meta.requiresAuth) router.push('/Flex') }
</script>

<style scoped>
.menu-drawer-backdrop { width: 100%; height: 100%; max-width: none; max-height: none; border: 0; margin: 0; }
.menu-drawer-backdrop:not([open]) { display: none; }
.menu-drawer-backdrop::backdrop { background: transparent; }
.menu-drawer-panel { max-height: calc(100dvh - 40px); overflow: auto; overscroll-behavior: contain; }
.head-search { min-width: 28px; width: 28px; padding: 0; }
.head-member-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 26px;
  padding: 0 9px;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  font-family: var(--font-mono);
  font-size: 11px;
  color: inherit;
  transition: border-color 0.18s ease, background 0.18s ease;
}
.head-member-pill:hover { border-color: var(--green); }
.head-member-dot { width: 5px; height: 5px; border-radius: 50%; background: currentColor; opacity: 0.55; }
.head-member-pill.is-vip .head-member-dot { background: var(--green); opacity: 1; box-shadow: 0 0 6px rgba(34, 197, 94, 0.75); }
.head-member-name { max-width: 72px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.head-member-pill small { font-size: 9.5px; font-weight: 700; color: var(--green-deep); letter-spacing: 0.05em; }
.morph-header.is-dark-surface .head-member-pill { border-color: rgba(255, 255, 255, 0.22); }
.morph-header.is-dark-surface .head-member-pill small { color: var(--green); }
.md-meta-row :deep(.app-search) { margin-top: 10px; }
.md-account-line { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.md-status-tag {
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.18);
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.08em;
  color: rgba(244, 242, 238, 0.72);
}
.md-status-tag.is-vip {
  border-color: rgba(34, 197, 94, 0.4);
  background: rgba(34, 197, 94, 0.12);
  color: var(--green);
}
.md-chip--ghost { background: transparent; cursor: pointer; }
@media(max-height:820px) { .menu-drawer-panel { padding: 24px 28px; } .md-top { margin-bottom: 16px; padding-bottom: 14px; } .md-nav-item { padding: 10px 0; } .md-meta-box { gap: 14px; padding: 18px; } }
@media(max-width:860px) { .head-member-pill { display: none; } }
@media(max-width:680px) { .nav-right {gap:7px;} .nav-brand {font-size:13px;} .md-top {margin-bottom:14px;padding-bottom:15px;} .md-nav-item {padding:8px 0;} .md-grid {gap:15px;} .menu-drawer-panel {padding:22px;} }
</style>
