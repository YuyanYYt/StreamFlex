<template>
  <footer ref="footer" class="finale-room">
    <div class="sec-wrap">
      <div class="ft-v3-stage" data-ft-stage>
        <canvas class="ft-fluid-canvas" data-ft-fluid aria-hidden="true"></canvas>
        <div class="ft-amp-bg"><button type="button" class="ft-sig-amp" data-ft-amp aria-label="播放流体签名动画">&amp;</button></div>
        <div class="ft-v3-pole-top">
          <button type="button" class="ft-sig-pole" data-ft-pole-l aria-label="点亮胶片签名">Film<span class="ft-pole-dot">.</span><span class="ft-pole-ext">01</span></button>
        </div>
        <div class="ft-v3-aside-r">
          <RouterLink to="/Flex/profile" class="ft-email">{{ en ? 'My archive' : '我的档案' }} ↗</RouterLink>
          <div class="ft-inline-nav"><RouterLink class="ft-link" to="/Flex/about">Guide</RouterLink><RouterLink class="ft-link" to="/Flex/history">History</RouterLink><RouterLink class="ft-link" to="/Flex/admin">Studio</RouterLink></div>
        </div>
        <div class="ft-v3-aside-l">
          <p class="ft-lead">{{ en ? 'Explore the film library, watch a series, or return to a saved frame.' : '浏览电影和剧集，或从上次停留的画面继续。' }}</p>
          <nav class="ft-inline-nav" aria-label="页脚导航">
            <RouterLink class="ft-link" to="/Flex/movies">Films</RouterLink><RouterLink class="ft-link" to="/Flex/series">Series</RouterLink><RouterLink class="ft-link" to="/Flex/lab">Lab</RouterLink><RouterLink class="ft-link" to="/Flex/hotlist">Charts</RouterLink><RouterLink class="ft-link" to="/Flex/vip">Members</RouterLink>
          </nav>
        </div>
        <div class="ft-v3-pole-bot"><button type="button" class="ft-sig-pole" data-ft-pole-r aria-label="点亮影像签名">Stream<span class="ft-pole-dot">.</span><span class="ft-pole-ext">fx</span></button></div>
      </div>
      <div class="ft-k-colophon"><span>StreamFlex · Moving Image Archive</span>
        <div class="ft-colophon-right"><a class="ft-icp-link" href="https://github.com/fo9c/fo9c.me" target="_blank" rel="noreferrer">Visual source · fo9c ↗</a></div>
      </div>
    </div>
  </footer>
</template>
<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { effectScope } from './effectScope'
import { language } from './language'
const en = computed(() => language.value === 'en')
const footer = ref(null)
const scope = effectScope()
onMounted(() => {
  const observer = scope.observe(IntersectionObserver, async ([entry]) => {
    if (!entry.isIntersecting) return
    observer.disconnect()
    const { mountFooterSignatures } = await import('./originalFinale')
    if (footer.value && !scope.signal.aborted) mountFooterSignatures(footer.value, scope)
  }, { rootMargin: '220px' })
  observer.observe(footer.value)
})
onBeforeUnmount(scope.dispose)
</script>
