<template>
  <div ref="root" class="film-works">
    <section class="works-hero">
      <ProjectorDustField variant="dark" :density="50" />
      <div class="ambient-type-wall" aria-hidden="true"></div>
      <div class="sec-wrap">
        <div class="eyebrow-mono">STREAMFLEX // {{ label }}</div>
        <h1>{{ heading }}</h1>
        <p class="works-subtitle">{{ description || title }}</p>
        <div class="filter-bar">
          <slot name="header-controls">
          <div class="filter-pills">
            <RouterLink v-for="link in links" :key="link.to" :to="link.to" class="filter-pill" active-class="is-active">{{ link.label }}</RouterLink>
          </div>
          </slot>
          <a v-if="!compact" href="#film-archive-index" class="filter-pill" @click.prevent="scrollToIndex">浏览全部片目 ↓</a>
          <span class="filter-status">SHOWING {{ items.length }} / {{ total }} TITLES</span>
        </div>
      </div>
    </section>
    <section v-if="hero" class="flagship-section">
      <div class="sec-wrap flagship-card" data-scroll-reveal>
        <div class="case-meta-bar">
          <span class="case-meta-id">FILM 01 // {{ hero.type === 'series' ? 'SERIES' : 'CINEMA' }} · {{ hero.year }}</span>
          <div class="metric-pills"><span v-for="item in [hero.quality, hero.region, hero.duration].filter(Boolean)" :key="item" class="metric-pill">{{ item }}</span></div>
        </div>
        <div class="flagship-title-row"><h2><RouterLink :to="watchLink(hero)">{{ hero.title }}</RouterLink></h2><RouterLink :to="watchLink(hero)" class="screen-link">进入放映室 ↗</RouterLink></div>
        <div class="oasis-breakdown-grid">
          <div class="breakdown-col"><small>01 // SYNOPSIS · 剧情</small><p>{{ hero.description || hero.subtitle || '暂无简介' }}</p></div>
          <div class="breakdown-col"><small>02 // GENRE · 类型</small><p>{{ hero.genres?.join(' / ') || '未分类' }}</p></div>
          <div class="breakdown-col"><small>03 // SCREENING · 放映</small><p>{{ [hero.quality,hero.duration,hero.vipOnly ? 'Pro 会员' : '公开放映'].filter(Boolean).join(' · ') }}</p></div>
        </div>
        <div class="slicer-arena" id="slicer-arena" role="slider" tabindex="0" aria-valuemin="5" aria-valuemax="95" aria-valuenow="54" aria-label="蓝图扫描位置，可用左右方向键调整，按住空格展开">
          <div class="arena-layer arena-blueprint">
            <div class="bp-crosshair-tl">ARCHIVE<br>{{ hero.year }}</div><div class="bp-crosshair-br">FORMAT<br>{{ hero.quality }}</div>
            <div class="arena-top"><span>CINEMATIC BLUEPRINT // FRAME STUDY</span><span>GRID 40PX</span></div>
            <div class="arena-big-title">{{ hero.title }}</div><div class="arena-bot"><span>{{ hero.region }}</span><span>{{ hero.duration }}</span></div>
          </div>
          <div class="arena-layer arena-reality" id="arena-reality">
            <div class="reality-media"><img :src="poster(hero)" :alt="usesPlate(hero) ? 'OASIS 展览插图' : hero.title"></div><div class="reality-scrim"></div>
            <div class="arena-top"><span class="arena-hud-pill">移动扫描 · 按住展开</span><span class="arena-hud-pill" id="rl-pct">32%</span></div>
            <div class="arena-big-title">{{ hero.title }}</div><div class="arena-bot"><span>{{ hero.quality }}</span><span>{{ usesPlate(hero) ? 'EXHIBITION PLATE' : 'FILM POSTER' }}</span></div>
          </div>
          <canvas id="arena-laser" aria-hidden="true"></canvas>
        </div>
      </div>
    </section>
    <div class="section-boundary"><canvas class="boundary-canvas" data-from="#16171A" data-to="#F3F1EC"></canvas></div>
    <section class="paper-works-section">
      <div class="sec-wrap">
        <template v-if="features.length">
          <div class="paper-sec-head" data-scroll-reveal><h2>Featured Screenings</h2><span>精选片目 // INTERACTIVE PREVIEWS</span></div>
          <div class="deep-dive-stack">
            <article v-for="(film,index) in features" :key="film.id" class="deep-dive-card" data-scroll-reveal>
              <div class="deep-dive-info">
                <header class="dd-header"><small>FILM 0{{ index + 2 }} // {{ film.year }} · {{ film.region }}</small><h3><RouterLink :to="watchLink(film)">{{ film.title }}</RouterLink></h3><p class="dd-lead">{{ film.description }}</p></header>
                <div class="dd-triad">
                  <div class="dd-triad-row"><strong>Genre 类型</strong><span>{{ film.genres?.join(' / ') }}</span></div>
                  <div class="dd-triad-row"><strong>Runtime 时长</strong><span>{{ film.duration }}</span></div>
                  <div class="dd-triad-row"><strong>Format 规格</strong><span>{{ film.quality }}</span></div>
                </div>
                <div class="stack-pills"><RouterLink class="stack-pill" :to="watchLink(film)">播放影片 ↗</RouterLink><span v-if="film.vipOnly" class="stack-pill">PRO</span></div>
              </div>
              <div class="canvas-preview-frame">
                <div class="preview-hud"><span class="live-dot">{{ index ? 'OPTICAL LENS' : 'FILM METADATA' }}</span><span :id="index ? 'glyph-hud-readout' : 'spatial-hud-coord'">{{ index ? '移动光学透镜' : '拖拽节点或平移画布' }}</span></div>
                <div class="preview-canvas-wrap">
                  <canvas :id="index ? 'glyph-preview-canvas' : 'spatial-preview-canvas'" aria-hidden="true"></canvas>
                  <div class="preview-footer-hud"><span class="badge">{{ index ? 'OPTICAL FIELD' : 'SIGNAL WIRE' }}</span><span class="badge">{{ film.quality }}</span></div>
                </div>
              </div>
            </article>
          </div>
        </template>
        <section ref="indexEl" id="film-archive-index" class="archive-section">
          <div class="paper-sec-head"><h2>Complete Film Index</h2><span>{{ title }} // {{ total }} 部</span></div>
          <slot name="search" />
          <slot name="toolbar" />
          <slot v-if="layout === 'grid'" name="grid" />
          <div
            v-if="layout !== 'grid' && items.length"
            class="archive-table-wrap"
            tabindex="0"
            aria-label="影片条目表"
            @pointermove="trackRowPointer"
            @pointerleave="hoveredRow = -1"
          >
            <table class="archive-table"><thead @pointerenter="hoveredRow = -1"><tr><th>YEAR</th><th>ID</th><th>影片</th><th>类型</th><th>画质 / 评分</th><th>查看</th></tr></thead>
              <tbody>
                <template v-for="(film, index) in items" :key="film.id">
                  <tr
                    class="archive-row"
                    :class="{ 'is-open': opened === film.id }"
                    @pointerenter="hoveredRow = index"
                    @click="toggle(film.id)"
                  >
                    <td class="col-mono">{{ film.year }}</td>
                    <td class="col-id">{{ String(index+1).padStart(2,'0') }}</td>
                    <td class="col-project">
                      <span>{{ film.title }}</span>
                      <span v-if="film.vipOnly" class="row-vip-tag">PRO</span>
                    </td>
                    <td><span class="domain-tag">{{ film.genres?.[0] || '未分类' }}</span></td>
                    <td class="col-mono">{{ [film.quality, film.rating != null ? `${Number(film.rating).toFixed(1)} 分` : ''].filter(Boolean).join(' · ') }}</td>
                    <td class="col-actions">
                      <RouterLink :to="watchLink(film)" class="play-row-link" @click.stop>播放 ↗</RouterLink>
                      <button type="button" class="inspect-btn" :aria-expanded="opened === film.id" :aria-label="(opened === film.id ? '收起' : '展开') + film.title">{{ opened === film.id ? 'CLOSE −' : 'INSPECT +' }}</button>
                    </td>
                  </tr>
                  <tr v-if="opened === film.id" class="archive-detail-row is-open" @pointerenter="hoveredRow = -1"><td colspan="6"><div class="archive-accordion-box">
                    <div class="acc-item"><small>剧情简介</small><p>{{ film.description }}</p></div><div class="acc-item"><small>地区 / 时长</small><p>{{ film.region }} · {{ film.duration }}</p></div><div class="acc-item"><small>放映室</small><p><RouterLink :to="watchLink(film)">播放《{{ film.title }}》 ↗</RouterLink></p></div>
                  </div></td></tr>
                </template>
              </tbody>
            </table>
          </div>
          <HoverPreviewPlate v-if="layout !== 'grid'" :items="items" :active-index="hoveredRow" :pointer-x="rowPointer.x" :pointer-y="rowPointer.y" />
          <div v-if="!items.length && !loading && !error" class="empty-state">暂时没有匹配的片目。</div>
          <slot name="status" />
        </section>
      </div>
    </section>
    <div class="section-boundary"><canvas class="boundary-canvas" data-from="#F3F1EC" data-to="#16171A"></canvas></div>
  </div>
</template>
<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { mountTypeWall } from '../gallery/originalWall'
import { isDemoPoster } from '../gallery/posters'
import HoverPreviewPlate from '../motion/HoverPreviewPlate.vue'
import ProjectorDustField from '../motion/ProjectorDustField.vue'
import { useScrollReveal } from '@/composables/useScrollReveal'
import oasisUrl from '@/assets/gallery/oasis.jpg'
import { mountWorksEffects } from './worksEffects'
import './works.css'

const props = defineProps({
  title: {type: String, required: true}, heading: {type: String, required: true},
  label: {type: String, default: 'MOVING IMAGE ARCHIVE'}, description: {type: String, default: ''},
  items: {type: Array, default: () => []}, total: {type: Number, default: 0},
  layout: {type: String, default: 'list'}, loading: Boolean, error: String, compact: Boolean
})
const route = useRoute()
const links = [{to:'/Flex/movies', label:'电影'}, {to:'/Flex/series', label:'剧集'}, {to:'/Flex/hotlist', label:'热榜'}]
const root = ref(null), indexEl = ref(null), opened = ref('')
useScrollReveal(root, () => props.items.length)
const hoveredRow = ref(-1)
const rowPointer = ref({ x: 0, y: 0 })
function trackRowPointer(event) {
  rowPointer.value = { x: event.clientX, y: event.clientY }
}
const hero = computed(() => props.compact ? null : props.items[0])
const features = computed(() => props.compact ? [] : props.items.slice(1,3))
const usesPlate = film => !film.posterUrl || isDemoPoster(film.posterUrl)
const poster = film => usesPlate(film) ? oasisUrl : film.posterUrl
const watchLink = film => ({name:'watch', params:{id:film.id}})
const toggle = id => { opened.value = opened.value === id ? '' : id }
const scrollToIndex = () => indexEl.value?.scrollIntoView({block:'start'})
let stopWall
onMounted(() => { stopWall = mountTypeWall(root.value) })
watch(() => [props.loading, indexEl.value], ([loading, element]) => {
  if (!loading && element && route.hash === '#film-archive-index') element.scrollIntoView({behavior:'instant', block:'start'})
}, {flush:'post'})
watch(() => [root.value,hero.value?.id,...features.value.map(f => [f.id,f.title,f.genres,f.quality,f.duration,f.year].join('|'))].join(':'), (_,__,cleanup) => {
  if (!root.value || !hero.value) return
  cleanup(mountWorksEffects(root.value, features.value[0] || hero.value))
}, {flush:'post', immediate:true})
onBeforeUnmount(() => stopWall?.())
</script>
<style scoped>
.film-works .sec-wrap { position: relative; z-index: 2; max-width: 1380px; margin-inline: auto; }
.film-works .works-hero h1, .film-works h2, .film-works h3, .film-works p { margin-top: 0; }
.film-works .archive-section { scroll-margin-top: 72px; }
.film-works .screen-link { color: #d8dfd8; font: 600 13px var(--font-mono); }
.film-works .arena-big-title { max-width: 15ch; overflow-wrap: anywhere; }
.film-works #spatial-preview-canvas { touch-action: none; }
.film-works .acc-item a { text-decoration: underline; }
.film-works .archive-table { min-width: 660px; }
.film-works .archive-table-wrap { overflow-x: auto; }
.film-works .row-vip-tag {
  display: inline-block;
  margin-left: 8px;
  padding: 1px 6px;
  border: 1px solid var(--line-strong);
  border-radius: 3px;
  font: 600 10px/1.3 var(--font-mono);
  color: var(--green-deep);
  vertical-align: middle;
}
.film-works .col-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  white-space: nowrap;
}
.film-works .play-row-link {
  padding: 5px 9px;
  border: 1px solid var(--line-strong);
  border-radius: 4px;
  font: 600 10.5px/1.2 var(--font-mono);
  color: var(--ink);
  background: var(--paper-elevated);
  transition: background .16s ease, color .16s ease, border-color .16s ease;
}
.film-works .play-row-link:hover {
  background: var(--dark-room);
  border-color: var(--dark-room);
  color: var(--paper);
}
@media (max-width: 650px) { .film-works .works-hero { padding: 110px 20px 38px; } .film-works .flagship-section, .film-works .paper-works-section { padding-inline: 20px; } .film-works .slicer-arena { height: 340px; } .film-works .preview-hud { flex-wrap: wrap; } .film-works .flagship-title-row, .film-works .paper-sec-head { flex-wrap: wrap; } .film-works .arena-big-title { font-size: 46px; } }
</style>
