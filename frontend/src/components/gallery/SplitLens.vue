<template>
  <div ref="frame" class="split-lens-frame" :class="{ 'is-dragging': dragging }"
       @pointerdown="startDrag" @pointermove="moveDrag" @pointerup="endDrag" @pointercancel="endDrag">
    <div class="lens-layer lens-code-layer">
      <canvas ref="canvas" class="split-glyph-canvas" aria-hidden="true"></canvas>
      <div class="lens-code-content">
        <div><span class="lens-kicker">SIDE B</span><h2 class="lens-display-title" lang="en">{{ rightTitle }}</h2></div>
        <span class="lens-meta-line">{{ rightCaption }}</span>
      </div>
    </div>
    <div ref="paper" class="lens-layer lens-reality-layer">
      <div class="lens-reality-content">
        <div><span class="lens-kicker">SIDE A</span><component :is="pageHeading ? 'h1' : 'h2'" class="lens-display-title" lang="en">Cinema.</component></div>
        <span class="lens-meta-line">影像档案</span>
      </div>
    </div>
    <div ref="seam" class="lens-seam" role="slider" tabindex="0" aria-label="调整两侧画面的分界"
         aria-valuemin="18" aria-valuemax="82" :aria-valuenow="Math.round(position)"
         @keydown.left.prevent="setPosition(position - 6)" @keydown.right.prevent="setPosition(position + 6)"
         @keydown.home.prevent="setPosition(18)" @keydown.end.prevent="setPosition(82)">
      <span class="lens-handle" aria-hidden="true">↔</span>
    </div>
  </div>
  <div class="split-control-strip">
    <span class="split-readout">{{ Math.round(position) }}% / {{ 100 - Math.round(position) }}%</span>
    <div class="split-presets" role="group" aria-label="视角预设">
      <button v-for="preset in presets" :key="preset.value" class="preset-btn" type="button"
              :aria-pressed="Math.abs(position - preset.value) < 1"
              @click="setPosition(preset.value)">{{ preset.label }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { mountSplitLens } from './splitLens'

const props = defineProps({
  pageHeading: Boolean,
  rightTitle: { type: String, default: 'Studio.' },
  rightCaption: { type: String, default: '内容运营' },
  rightPreset: { type: String, default: '运营' }
})
const presets = computed(() => [
  { label: '影像', value: 76 },
  { label: '平衡', value: 50 },
  { label: props.rightPreset, value: 24 }
])
const frame = ref(null)
const canvas = ref(null)
const paper = ref(null)
const seam = ref(null)
const position = ref(50)
const dragging = ref(false)
let scene

function setPosition(value) {
  position.value = Math.min(82, Math.max(18, value))
  scene?.redraw()
}
function startDrag(event) {
  if (event.button !== 0) return
  dragging.value = true
  frame.value.setPointerCapture(event.pointerId)
  moveDrag(event)
}
function moveDrag(event) {
  if (!dragging.value) return
  const rect = frame.value.getBoundingClientRect()
  setPosition((event.clientX - rect.left) * 100 / Math.max(1, rect.width))
}
function endDrag() { dragging.value = false }

onMounted(() => { scene = mountSplitLens(frame.value, canvas.value, paper.value, seam.value, () => position.value) })
onBeforeUnmount(() => scene?.dispose())
</script>

<style scoped>
.split-lens-frame {
  position: relative;
  max-width: 1380px;
  margin: 0 auto;
  min-height: clamp(540px, 72vh, 660px);
  border-radius: 16px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  overflow: hidden;
  background: var(--dark-room);
  box-shadow: 0 32px 90px rgba(0, 0, 0, 0.42);
  user-select: none;
}

.lens-layer {
  position: absolute;
  inset: 0;
  display: grid;
  grid-template-columns: 1fr 1fr;
  padding: clamp(28px, 4vw, 52px);
}

/* Bottom Layer: Dark Room (CODE) */
.lens-code-layer {
  background: #131417;
  color: #F4F2EE;
  z-index: 1;
}

.split-glyph-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: block;
  z-index: 0;
  opacity: 0.92;
}

.lens-code-content {
  grid-column: 2;
  position: relative;
  z-index: 2;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  align-items: flex-end;
  text-align: right;
  padding-left: clamp(24px, 4vw, 56px);
  pointer-events: none;
}

/* Top Clipped Layer: Warm Paper (REALITY) */
.lens-reality-layer {
  background-color: var(--paper);
  background-image:
    linear-gradient(to right, rgba(17, 18, 20, 0.05) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(17, 18, 20, 0.05) 1px, transparent 1px);
  background-size: 36px 36px;
  color: var(--ink);
  z-index: 2;
  clip-path: inset(0 50% 0 0);
  will-change: clip-path;
}

.lens-reality-content {
  grid-column: 1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  align-items: flex-start;
  padding-right: clamp(24px, 4vw, 56px);
  max-width: 600px;
}

.lens-kicker {
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  color: #147143;
}

.lens-code-content .lens-kicker {
  color: var(--green);
}

.lens-display-title {
  font-family: var(--font-display);
  font-size: clamp(44px, 5.6vw, 82px);
  font-weight: 700;
  line-height: 0.94;
  letter-spacing: -0.048em;
  margin: 14px 0 18px;
  text-wrap: balance;
}

.lens-lead {
  font-size: clamp(14.5px, 1.25vw, 16.5px);
  line-height: 1.72;
  color: #363531;
  max-width: 460px;
}

.lens-code-content .lens-lead {
  color: rgba(244, 242, 238, 0.72);
}

.lens-meta-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--muted);
  letter-spacing: 0.03em;
}

.lens-code-content .lens-meta-line {
  justify-content: flex-end;
  color: rgba(244, 242, 238, 0.52);
}

.lens-sep {
  opacity: 0.45;
}

.lens-code-spec {
  margin-top: 22px;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: rgba(244, 242, 238, 0.8);
}

.lens-code-spec span {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.lens-code-spec em {
  font-style: normal;
  color: rgba(244, 242, 238, 0.4);
  font-size: 10.5px;
}

/* Interactive Seam Divider */
.lens-seam {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 50%;
  width: 2px;
  background: var(--green);
  box-shadow: 0 0 18px rgba(34, 197, 94, 0.75);
  z-index: 6;
  cursor: ew-resize;
  transform: translateX(-1px);
}

.lens-handle {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 42px;
  height: 42px;
  border-radius: 50%;
  background: #111214;
  border: 1.5px solid var(--green);
  color: #F4F2EE;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: var(--font-mono);
  font-size: 12px;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.45);
  cursor: ew-resize;
  transition: transform 0.18s ease, background 0.18s ease, color 0.18s ease;
}

.lens-handle:hover,
.split-lens-frame.is-dragging .lens-handle {
  transform: translate(-50%, -50%) scale(1.08);
  background: var(--green);
  color: #08110B;
}

.split-control-strip {
  max-width: 1380px;
  margin: 18px auto 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px 24px;
  padding: 16px 22px;
  border-radius: 12px;
  background: #1C1E23;
  border: 1px solid var(--line-dark);
  color: #F4F2EE;
}

.split-conviction {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 260px;
  flex: 1 1 360px;
}

.split-conviction-readout {
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0.05em;
  color: var(--green);
}

.split-conviction-line {
  font-size: 14px;
  line-height: 1.5;
  color: rgba(244, 242, 238, 0.86);
}

.split-presets {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
}

.preset-btn {
  height: 30px;
  padding: 0 13px;
  border-radius: 999px;
  border: none;
  background: transparent;
  color: rgba(244, 242, 238, 0.65);
  font-family: var(--font-mono);
  font-size: 11px;
  white-space: nowrap;
  cursor: pointer;
  transition: background 0.18s ease, color 0.18s ease;
}

.preset-btn:hover {
  color: #FFFFFF;
}

.preset-btn.is-active {
  background: var(--paper);
  color: var(--ink);
  font-weight: 600;
}


.split-lens-frame { width: 100%; min-height: clamp(310px, 56vh, 600px); touch-action: pan-y; }
.lens-layer { padding: clamp(12px, 2.4vw, 38px); }
.lens-display-title { margin: .5rem 0 0; font-size: clamp(28px, 4vw, 70px); }
.lens-code-content { padding-left: 0; }
.lens-reality-content { padding-right: 0; }
.lens-kicker { font-size: 10px; }
.lens-seam { touch-action: none; }
.split-control-strip { width: 100%; justify-content: space-between; padding: 0; margin: 0; }
.split-readout { color: #cfcdc6; font: .75rem/1.4 var(--font-mono); }
.preset-btn[aria-pressed=true] { color: #101511; background: var(--green); border-color: var(--green); }
@media (max-width: 720px) {
  .split-lens-frame { min-height: 230px; }
  .split-control-strip { gap: .55rem; }
  .lens-display-title { font-size: clamp(27px, 8.3vw, 49px); }
}
</style>
