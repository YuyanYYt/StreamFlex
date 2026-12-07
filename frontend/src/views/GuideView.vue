<template>
  <div ref="root" class="film-guide">
    <section class="guide-lens" aria-label="关于 StreamFlex">
      <div class="sec-wrap">
        <SplitLens page-heading right-title="Archive." right-caption="StreamFlex 观影指南" right-preset="片库" />
      </div>
    </section>
    <div class="section-boundary"><canvas class="boundary-canvas" data-from="#16171A" data-to="#F3F1EC"></canvas></div>
    <section class="calibration-paper-room">
      <div class="sec-wrap">
        <header class="sec-head-editorial">
          <div><span class="kicker">观影指南 / StreamFlex</span><h2>The Screening Map.</h2></div>
          <p>点选坐标，找到想去的展区。</p>
        </header>
        <div class="coord-bench">
          <div class="coord-plane-wrap">
            <canvas id="coord-canvas" aria-label="影像展区坐标，可用右侧按钮选择"></canvas>
            <span class="coord-axis-label axis-top">DISCOVER</span><span class="coord-axis-label axis-bot">EXPLORE</span>
            <span class="coord-axis-label axis-left">FILM</span><span class="coord-axis-label axis-right">FORM</span>
          </div>
          <aside class="coord-inspector">
            <div>
              <div class="inspector-meta tabular"><strong>ANCHOR {{ (active + 1).toString().padStart(2, '0') }} / 06</strong><span>X {{ station.x.toFixed(2) }} · Y {{ station.y.toFixed(2) }}</span></div>
              <h3 class="inspector-title">{{ station.title }}</h3>
              <p class="inspector-assertion">{{ station.description }}</p>
              <div class="coord-node-selector" role="group" aria-label="选择展区">
                <button v-for="(place, i) in stations" :key="place.to" type="button" class="node-switch-btn"
                  :class="{ 'is-active': i === active }" :aria-pressed="i === active" @click="active = i">{{ place.short }}</button>
              </div>
            </div>
            <div class="inspector-footer"><RouterLink class="inspector-link" :to="station.to">{{ station.title }} ↗</RouterLink></div>
          </aside>
        </div>
        <header class="sec-head-editorial">
          <div><span class="kicker">动作 · 色彩 · 空间</span><h2>Visual Calibration.</h2></div>
          <p>切换下方开关，比较两种画面处理。</p>
        </header>
        <div class="taste-grid">
          <article v-for="(study, key) in studies" :key="key" class="taste-module">
            <div class="taste-stage"><canvas :id="'taste-canvas-' + key" :aria-label="study.title"></canvas><span class="taste-stage-caption">{{ study.caption }}</span></div>
            <div class="taste-body">
              <div><div class="taste-head-row"><h3>{{ study.title }}</h3></div><p class="taste-note">{{ study.options[modes[key]] }}</p></div>
              <div class="taste-segmented" role="group" :aria-label="study.title">
                <button v-for="(name, value) in study.labels" :key="value" type="button" class="seg-opt"
                  :class="{ 'is-active': modes[key] === value }" :aria-pressed="modes[key] === value" @click="modes[key] = value">{{ name }}</button>
              </div>
            </div>
          </article>
        </div>
      </div>
    </section>
    <div class="section-boundary"><canvas class="boundary-canvas" data-from="#F3F1EC" data-to="#16171A"></canvas></div>
    <section class="about-dark-room">
      <div class="ambient-type-wall" aria-hidden="true"></div>
      <div class="sec-wrap">
        <header class="dark-sec-head"><div><span class="kicker">观影档案</span><h2>The Screening Guide.</h2></div></header>
        <div class="spec-grid">
          <RouterLink v-for="tool in shortcuts" :key="tool.to" :to="tool.to" class="spec-cell">
            <span class="spec-num">{{ tool.label }}</span><h3>{{ tool.title }} ↗</h3><p>{{ tool.description }}</p>
          </RouterLink>
        </div>
        <div v-if="failed" class="guide-error-box" role="status">
          <span>片单暂时无法加载。</span>
          <button type="button" class="md-chip" @click="load">重新加载</button>
        </div>
        <div v-if="selectedMovie" class="diet-wrapper">
          <header class="dark-sec-head"><div><span class="kicker">热门推荐</span><h2>Screening Wall.</h2></div></header>
          <div class="diet-strip" role="group" aria-label="选片墙">
            <button v-for="movie in popular" :key="movie.id" class="diet-card" type="button"
              :class="{ 'is-active': selectedMovie.id === movie.id }" :aria-pressed="selectedMovie.id === movie.id" @click="selection = movie.id">
              <span class="diet-kind">{{ movie.genres?.join(' / ') }}</span><strong class="diet-title">{{ movie.title }}</strong><span class="diet-sub">{{ movie.year }} · {{ movie.quality }}</span>
            </button>
          </div>
          <div class="diet-footnote-panel" aria-live="polite">
            <RouterLink class="diet-footnote-label" :to="{ name: 'watch', params: { id: selectedMovie.id } }">播放影片 ↗</RouterLink>
            <p class="diet-footnote-text">{{ selectedMovie.description }}</p>
          </div>
        </div>
        <template v-if="latest.length">
          <header class="dark-sec-head"><div><span class="kicker">最新上架</span><h2>New on Screen.</h2></div></header>
          <div class="elevation-list"><RouterLink v-for="movie in latest" :key="movie.id" class="elevation-row" :to="{ name: 'watch', params: { id: movie.id } }">
            <span class="el-datum tabular">{{ movie.year }} / {{ movie.region }}</span><div><h3 class="el-role">{{ movie.title }}</h3><p class="el-summary">{{ movie.subtitle }}</p></div>
            <span class="el-org">{{ movie.duration }} ↗</span>
          </RouterLink></div>
        </template>
        <div v-if="sections.length" class="now-grid">
          <RouterLink v-for="section in sections" :key="section.id" class="now-card" :to="{ name: 'section-feed', params: { sectionId: section.id } }">
            <div class="now-tag">COLLECTION</div><h3>{{ section.title }} ↗</h3><p>{{ section.description }}</p>
          </RouterLink>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import http from '@/api/http'
import { debounceRefresh, isMediaRefreshEvent, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'
import SplitLens from '@/components/gallery/SplitLens.vue'
import { mountTypeWall } from '@/components/gallery/originalWall'
import { mountGuide } from '@/components/about/calibrations'
import '@/components/about/about.css'

const stations = [
  { short: 'Home', title: '本期放映', description: '观看本期选片，或进入首页的剧集展柜。', to: '/Flex', x: .14, y: .26, primary: true },
  { short: 'Films', title: '电影片库', description: '按类型、地区和年份查找长片。', to: '/Flex/movies', x: -.62, y: .64 },
  { short: 'Series', title: '剧集片库', description: '查看剧集简介与放映信息。', to: '/Flex/series', x: .12, y: .78 },
  { short: 'Charts', title: '全站热榜', description: '查看全站、电影和剧集三个榜单。', to: '/Flex/hotlist', x: .56, y: -.58 },
  { short: 'Lab', title: '影像实验室', description: '进入光学终端，调节实时图形实验。', to: '/Flex/lab', x: .72, y: .34 },
  { short: 'Pro', title: '会员专区', description: '查看会员权益与专属片单。', to: '/Flex/vip', x: .42, y: -.18 }
]
const studies = {
  motion: { title: 'Physical Damping', caption: '点击画面改变落点', labels: { default: '线性', calibrated: '弹簧' }, options: { default: '光标以恒定步长移向落点。', calibrated: '光标带着惯性转向，轨迹逐渐稳定。' } },
  signal: { title: 'Signal Density', caption: '移动指针扰动色点', labels: { default: '多色', calibrated: '绿光' }, options: { default: '多种高饱和色散布于点阵。', calibrated: '绿光集中在指针附近的少量节点。' } },
  spatial: { title: 'Spatial Context', caption: '移动指针查看分支', labels: { default: '线性', calibrated: '空间' }, options: { default: '条目随时间依次排列。', calibrated: '分支并排展开，最后汇入共同节点。' } }
}
const shortcuts = [
  { label: 'Search', title: '检索片库', description: '按片名、类型或剧情线索寻找影片。', to: '/Flex/search' },
  { label: 'Journal', title: '继续观看', description: '从上次离开的时间点继续。', to: '/Flex/history' },
  { label: 'Archive', title: '我的收藏', description: '打开个人片单。', to: '/Flex/profile?tab=favorites' },
  { label: 'Optical Lab', title: '光学实验', description: '探索字符、物理与三维影像。', to: '/Flex/lab' }
]
const root = ref(null), active = ref(0), selection = ref(''), sections = ref([]), failed = ref(false)
const station = computed(() => stations[active.value])
const modes = reactive({ motion: 'calibrated', signal: 'calibrated', spatial: 'calibrated' })
const popular = computed(() => sections.value.find(s => s.id === 'popular')?.items || [])
const latest = computed(() => sections.value.find(s => s.id === 'latest')?.items || [])
const selectedMovie = computed(() => popular.value.find(m => m.id === selection.value) || popular.value[0])
let stopGuide, stopWall
const controller = new AbortController()
async function load() {
  try {
    const { data } = await http.get('/home', { signal: controller.signal })
    sections.value = data.sections || []
    failed.value = false
  } catch { if (!controller.signal.aborted) failed.value = true }
}
const refresh = debounceRefresh(load)
useRealtimeRefresh(event => { if (isMediaRefreshEvent(event)) refresh() })
onMounted(() => {
  stopGuide = mountGuide(root.value, stations, active, modes)
  stopWall = mountTypeWall(root.value)
  load()
})
onBeforeUnmount(() => { stopGuide?.(); stopWall?.(); controller.abort() })
</script>

<style scoped>
.film-guide :where(h2,h3,p) { margin: 0; }
.guide-lens { background: var(--dark-room); padding: 96px clamp(20px,4vw,52px) 48px; }
.guide-lens .sec-wrap { display: grid; gap: 18px; }
.guide-lens :deep(.split-lens-frame) { min-height: clamp(320px,70svh,660px); }
.guide-lens :deep(.lens-display-title) { font-size: clamp(36px,6vw,90px); }
.guide-lens :deep(.split-control-strip) { padding: 12px 18px; }
.diet-kind, .diet-title, .diet-sub { display: block; }
.about-dark-room { border-bottom: 1px solid var(--line-dark); }
.guide-error-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 18px 22px;
  margin-bottom: 48px;
  border: 1px solid var(--line-dark);
  border-radius: 10px;
  background: #1b1d22;
  font-family: var(--font-mono);
  font-size: 13px;
  color: rgba(244, 242, 238, 0.85);
}
</style>
