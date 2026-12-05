<template>
<div ref="root" @click="navigate" class="lab-block" id="lab-peeks" data-lab-scheme="aristide">
          <div class="lab-head">
            <h2>Series in Motion</h2>
            <div class="lab-head-right">
              <div class="lab-scheme-bar" role="group" aria-label="选择剧集展廊布局">
                <button type="button" class="lab-scheme-btn is-active" data-lab-opt="aristide" aria-pressed="true"><span class="lab-scheme-num">01</span><span>胶片光圈</span></button>
                <span class="lab-scheme-sep" aria-hidden="true">/</span>
                <button type="button" class="lab-scheme-btn" data-lab-opt="bezel" aria-pressed="false"><span class="lab-scheme-num">02</span><span>磨砂铝框斜流</span></button>
                <span class="lab-scheme-sep" aria-hidden="true">/</span>
                <button type="button" class="lab-scheme-btn" data-lab-opt="canvas" aria-pressed="false"><span class="lab-scheme-num">03</span><span>无限拖拽画布</span></button>
                <span class="lab-scheme-sep" aria-hidden="true">/</span>
                <button type="button" class="lab-scheme-btn" data-lab-opt="wheel" aria-pressed="false"><span class="lab-scheme-num">04</span><span>3D 弧面展台</span></button>
              </div>
              <a href="/Flex/sections/series" class="lab-enter-link" data-i18n-en="Browse series" data-i18n-zh="全部剧集">Browse series</a>
            </div>
          </div>

          <!-- PARADIGM 01: ARISTIDE BENOIST SIGNATURE OPTICAL SLIT FILMSTRIP -->
          <div class="lab-mode-panel" data-lab-mode="aristide">
            <div class="ab-stage-wrap" id="js-ab-wrap">
              <div class="ab-ruler-bar">
                <div class="ab-ruler-count" id="js-ab-count">01 <span>/ 06</span></div>
                <div class="ab-ruler-track" aria-hidden="true">
                  <div class="ab-ruler-ticks" id="js-ab-ticks"></div>
                  <div class="ab-ruler-needle"></div>
                </div>
                <div class="ab-ruler-hint" data-i18n-en="DRAG · SCROLL · CLICK CENTER TO EXPAND" data-i18n-zh="拖拽 · 滑动 · 点击居中展品展开">DRAG · SCROLL · CLICK CENTER TO EXPAND</div>
              </div>

              <div class="ab-viewport" id="js-ab-viewport" tabindex="0" role="region" aria-label="Optical filmstrip prototype showcase">
                <div class="ab-reticle" aria-hidden="true"></div>
                <div class="ab-cursor-tag" id="js-ab-cursor" aria-hidden="true">+ DRAG</div>
              </div>

              <div class="ab-caption-bar">
                <div>
                  <div class="ab-cap-meta">
                    <span class="ab-cap-code" id="js-ab-code">01 · SYSTEM</span>
                    <span aria-hidden="true">·</span>
                    <span id="js-ab-medium">WebGL / Spatial Engine</span>
                    <span aria-hidden="true">·</span>
                    <span id="js-ab-year">2026</span>
                  </div>
                  <div class="ab-cap-title-mask">
                    <h3 class="ab-cap-title" id="js-ab-title"></h3>
                  </div>
                  <p class="ab-cap-desc" id="js-ab-desc"></p>
                </div>
                <div class="ab-cap-actions">
                  <div class="ab-step-group" role="group" aria-label="切换实验">
                    <button type="button" class="ab-step-btn" id="js-ab-prev" aria-label="Previous prototype">←</button>
                    <button type="button" class="ab-step-btn" id="js-ab-next" aria-label="Next prototype">→</button>
                  </div>
                  <div class="ab-cap-links">
                    <button type="button" class="ab-inspect-btn" id="js-ab-inspect" data-i18n-en="Expand Preview ↗" data-i18n-zh="展开画幅细看 ↗">Expand Preview ↗</button>
                    <a href="/Flex/series" class="lab-wheel-open" id="js-ab-open" data-i18n-en="Watch →" data-i18n-zh="立即播放 →">Watch →</a>
                  </div>
                </div>
              </div>

              <!-- Seamless In-Stage Expanded Showcase -->
              <div class="ab-expand-panel" id="js-ab-expand" aria-hidden="true">
                <div class="ab-expand-inner">
                  <div class="ab-expand-monitor lm-chassis">
                    <div class="lm-chassis-glass">
                      <div class="ab-expand-media-host" id="js-ab-expand-slides"></div>
                    </div>
                    <div class="lm-chassis-bar">
                      <span class="lm-chassis-title" id="js-ab-ex-bar-title"></span>
                      <span class="lm-chassis-meta" id="js-ab-ex-bar-meta">01 · SYSTEM</span>
                    </div>
                  </div>
                  <div class="ab-expand-dossier">
                    <div class="ab-expand-top">
                      <span class="ab-expand-kicker" id="js-ab-ex-kicker">01 / 06 · SYSTEM</span>
                      <button type="button" class="ab-expand-close" id="js-ab-close" data-i18n-en="CLOSE [ESC] ✕" data-i18n-zh="收起 [ESC] ✕">CLOSE [ESC] ✕</button>
                    </div>
                    <div class="ab-expand-body">
                      <h3 class="ab-expand-title" id="js-ab-ex-title"></h3>
                      <p class="ab-expand-desc" id="js-ab-ex-desc"></p>
                      <div class="ab-expand-specs">
                        <div class="ab-spec-item">
                          <span class="ab-spec-label" data-i18n-en="SCALE" data-i18n-zh="体量">SCALE</span>
                          <span class="ab-spec-val" id="js-ab-ex-scale">SYSTEM</span>
                        </div>
                        <div class="ab-spec-item">
                          <span class="ab-spec-label" data-i18n-en="MEDIUM" data-i18n-zh="媒介">MEDIUM</span>
                          <span class="ab-spec-val" id="js-ab-ex-medium">WebGL / 3D</span>
                        </div>
                        <div class="ab-spec-item">
                          <span class="ab-spec-label" data-i18n-en="YEAR" data-i18n-zh="年份">YEAR</span>
                          <span class="ab-spec-val" id="js-ab-ex-year">2026</span>
                        </div>
                      </div>
                    </div>
                    <div class="ab-expand-foot">
                      <div class="ab-step-group">
                        <button type="button" class="ab-step-btn" id="js-ab-ex-prev" aria-label="Previous prototype">←</button>
                        <button type="button" class="ab-step-btn" id="js-ab-ex-next" aria-label="Next prototype">→</button>
                      </div>
                      <a href="/Flex/series" class="lab-wheel-open" id="js-ab-ex-open" data-i18n-en="Watch →" data-i18n-zh="立即播放 →">Watch →</a>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- PARADIGM 02: ELEVATED MACHINED-BEZEL TILTED RIBBON -->
          <div class="lab-mode-panel" data-lab-mode="bezel">
            <div class="lm-bleed-bez">
              <div class="lm-plane-bez" id="js-lm-bezel"></div>
            </div>
          </div>

          <!-- PARADIGM 03: INFINITE 2D FREE-ROAM SPATIAL CANVAS -->
          <div class="lab-mode-panel" data-lab-mode="canvas">
            <div class="lab-canvas-bleed" id="js-lab-canvas-stage">
              <div class="lab-canvas-dots" id="js-lab-canvas-dots" aria-hidden="true"></div>
              <div class="lab-canvas-world" id="js-lab-canvas-world"></div>
              <div class="lab-canvas-hud">
                <span id="js-lab-canvas-coords">X +000 · Y +000</span>
                <span data-i18n-en="GRAB &amp; DRAG FREELY IN 2D SPACE" data-i18n-zh="按住画布向任意方向自由拖拽探索">GRAB &amp; DRAG FREELY IN 2D SPACE</span>
              </div>
            </div>
          </div>

          <!-- PARADIGM 04: 3D ORBITAL GALLERY STAGE -->
          <div class="lab-mode-panel" data-lab-mode="wheel">
            <div class="lab-wheel-wrap">
              <div class="lab-wheel-stage" id="js-lab-wheel-stage"></div>
              <div class="lab-wheel-hud">
                <div>
                  <div class="lab-wheel-info-top">
                    <span class="lab-wheel-code" id="js-wheel-code">01 · SYSTEM</span>
                    <span class="lab-wheel-hint" data-i18n-en="DRAG OR CLICK TO DIAL" data-i18n-zh="左右拖拽或点选切换">DRAG OR CLICK TO DIAL</span>
                  </div>
                  <h3 class="lab-wheel-title" id="js-wheel-title"></h3>
                  <p class="lab-wheel-desc" id="js-wheel-desc"></p>
                </div>
                <div class="lab-wheel-controls">
                  <div class="lab-wheel-dial" id="js-wheel-dial" role="tablist" aria-label="Lab 展品刻度"></div>
                  <a href="/Flex/series" class="lab-wheel-open" id="js-wheel-open" data-i18n-en="Watch" data-i18n-zh="立即播放">Watch</a>
                </div>
              </div>
            </div>
          </div>
        </div>
</template>
<script setup>
import { onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { mountExhibits } from './originalExhibits'
import { language, localizeGallery } from './language'
const router = useRouter()
function navigate(event) {
  const link = event.target.closest('a[href]')
  if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return
  if (link.origin !== location.origin || !link.pathname.startsWith('/Flex/')) return
  event.preventDefault()
  router.push(link.pathname + link.search + link.hash)
}
const props = defineProps({ films: { type: Array, required: true } })
const root = ref(null)
let dispose
onMounted(() => {
  localizeGallery(root.value)
  dispose = mountExhibits(root.value, props.films)
})
watch(language, () => { if (root.value) localizeGallery(root.value) })
onBeforeUnmount(() => dispose?.())
</script>
