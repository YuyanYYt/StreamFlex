<template>
  <div class="wsg-shell">
    <!-- Top HUD Bar -->
    <div class="wsg-hud-top">
      <span class="wsg-live">
        <i :class="{ 'is-amber': activeModuleId === 'Q6', 'is-cyan': activeModuleId === 'Q7' }"></i>
        LIVE SIGNAL FLOW // {{ activeStatusLabel }}
      </span>
      <div class="wsg-hud-right">
        <span class="wsg-pan-readout">PAN ({{ Math.round(pan.x) }}, {{ Math.round(pan.y) }})</span>
        <button type="button" class="wsg-reset-btn" @click="resetPositions">RESET</button>
      </div>
    </div>

    <!-- Pan-Only Spatial Dot-Matrix Stage -->
    <div
      ref="stageRef"
      class="wsg-stage"
      :class="{ 'is-panning': drag?.kind === 'pan' }"
      :style="{ backgroundPosition: `${pan.x}px ${pan.y}px` }"
      @pointerdown="onStagePointerDown"
      @pointermove="onStagePointerMove"
      @pointerup="onStagePointerUp"
      @pointercancel="onStagePointerUp"
    >
      <div class="wsg-world" :style="{ transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${fitScale})` }">
        <!-- Cubic Bezier Signal Wires + Travelling Orbs -->
        <svg class="wsg-svg" width="618" height="266" overflow="visible">
          <defs>
            <filter id="wsg-glow" x="-120%" y="-120%" width="340%" height="340%">
              <feGaussianBlur stdDeviation="3.4" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          <g v-for="(wire, idx) in wires" :key="wire.id" :class="{ 'is-inactive': wire.state === 'idle' || wire.state === 'bypass' }">
            <path
              v-if="wire.state === 'active' || wire.state === 'done'"
              :d="wire.d"
              fill="none"
              :stroke="wire.glow"
              stroke-width="4.5"
              stroke-linecap="round"
            />
            <path
              :d="wire.d"
              fill="none"
              :stroke="wire.stroke"
              :stroke-width="wire.state === 'active' ? 2.0 : 1.3"
              :stroke-dasharray="wire.dashed ? '4 4' : undefined"
              stroke-linecap="round"
            />
            <circle
              v-if="wire.state === 'active' || wire.state === 'done'"
              :cx="orbAt(wire, idx).x"
              :cy="orbAt(wire, idx).y"
              :r="wire.state === 'active' ? 3.8 : 2.7"
              :fill="wire.orb"
              filter="url(#wsg-glow)"
            />
          </g>
        </svg>

        <!-- Strict Grid-Aligned Spatial Pipeline Nodes -->
        <div
          v-for="node in nodes"
          :key="node.id"
          role="button"
          tabindex="0"
          class="wsg-node"
          :class="[
            `is-${nodeState(node.id)}`,
            {
              'is-selected': selectedModuleId === node.id,
              'is-review': node.id === 'Q6',
              'is-fallback': node.id === 'Q7'
            }
          ]"
          :style="{
            width: `${node.w}px`,
            height: `${node.h}px`,
            transform: `translate3d(${node.x}px, ${node.y}px, 0)`
          }"
          @pointerdown.stop="onNodePointerDown($event, node)"
          @keydown.enter.space.prevent="emit('select-module', node.id)"
        >
          <span class="wsg-pin wsg-pin--in" aria-hidden="true"></span>
          <span class="wsg-pin wsg-pin--out" aria-hidden="true"></span>

          <div class="wsg-node__row">
            <span class="wsg-node__id">{{ node.id }}{{ node.valve ? '★' : '' }}</span>
            <span class="wsg-node__badge">{{ nodeBadgeText(node.id) }}</span>
          </div>
          <strong class="wsg-node__title">{{ node.title }}</strong>
          <small class="wsg-node__sub">{{ nodeSubText(node) }}</small>
        </div>
      </div>

      <!-- Bottom HUD Strip -->
      <div class="wsg-hud-bottom">
        <span class="wsg-chip">SIGNAL WIRE</span>
        <span class="wsg-tip">点击节点切换遥测详情 · 拖动空白平移</span>
        <span class="wsg-chip">{{ bottomModeChip }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'

const props = defineProps({
  steps: { type: Array, default: () => [] },
  activeStepIndex: { type: Number, default: 0 },
  finished: { type: Boolean, default: false },
  selectedModuleId: { type: String, default: 'Q1' }
})

const emit = defineEmits(['select-module'])

// Strictly aligned 3-Column x 3-Row grid (Uniform w=166, h=58, exact row baselines y=16, 98, 180)
const BASE_NODES = [
  { id: 'Q1', title: '影片绑定与意图', defaultSub: '版本锁定 · 无思考路由', valve: false, x: 18, y: 16, w: 166, h: 58 },
  { id: 'Q2', title: '帧向量与词项召回', defaultSub: '2048D + 倒排初筛', valve: false, x: 18, y: 98, w: 166, h: 58 },
  { id: 'Q3', title: '阀门二 · 图谱扩展', defaultSub: '两跳关系与称谓线索', valve: true, x: 226, y: 16, w: 166, h: 58 },
  { id: 'Q4', title: '原话与同场编排', defaultSub: '18.5k/22k 防挤占', valve: false, x: 226, y: 98, w: 166, h: 58 },
  { id: 'Q6', title: '定点原片核验', defaultSub: '按需 12s 音画直读', valve: false, x: 226, y: 180, w: 166, h: 58 },
  { id: 'Q5', title: '阀门三 · 归属成文', defaultSub: '说话人核定 · 流式生成', valve: true, x: 434, y: 16, w: 166, h: 58 },
  { id: 'Q8', title: '引用卡片与跳帧', defaultSub: '#clip-C* 毫秒寻址', valve: false, x: 434, y: 98, w: 166, h: 58 },
  { id: 'Q7', title: '慢思考证据循环', defaultSub: '多轮缺口补证兜底', valve: false, x: 434, y: 180, w: 166, h: 58 }
]

const WIRE_DEFS = [
  { id: 'Q1-Q2', from: 'Q1', to: 'Q2', kind: 'col' },
  { id: 'Q2-Q3', from: 'Q2', to: 'Q3', kind: 'lr' },
  { id: 'Q3-Q4', from: 'Q3', to: 'Q4', kind: 'col' },
  { id: 'Q4-Q5', from: 'Q4', to: 'Q5', kind: 'lr' },
  { id: 'Q5-Q6', from: 'Q5', to: 'Q6', kind: 'review_req' },
  { id: 'Q6-Q4', from: 'Q6', to: 'Q4', kind: 'review_ret' },
  { id: 'Q5-Q8', from: 'Q5', to: 'Q8', kind: 'col' },
  { id: 'Q5-Q7', from: 'Q5', to: 'Q7', kind: 'fallback_down' },
  { id: 'Q7-Q6', from: 'Q7', to: 'Q6', kind: 'fallback_rev' },
  { id: 'Q7-Q8', from: 'Q7', to: 'Q8', kind: 'fallback_up' }
]

const nodes = ref(BASE_NODES.map((n) => ({ ...n })))
const stageRef = ref(null)
const pan = reactive({ x: 8, y: 8 })
const fitScale = ref(1)
const clock = ref(0)
let rafId = 0
let resizeObs = null

const activeModuleId = computed(() => {
  if (props.finished) return 'Q8'
  return props.steps[props.activeStepIndex]?.moduleId || 'Q1'
})

const hasReviewInRun = computed(() => props.steps.some((s) => s.moduleId === 'Q6'))
const hasFallbackInRun = computed(() => props.steps.some((s) => s.moduleId === 'Q7'))

const bottomModeChip = computed(() => {
  if (hasFallbackInRun.value) return 'Q5 → Q7 EVIDENCE LOOP'
  if (hasReviewInRun.value) return 'Q5 ⇄ Q6 REVIEW LOOP'
  return 'FAST DIRECT PATH'
})

const activeStatusLabel = computed(() => {
  if (props.finished) return 'ALL STAGES COMPLETE ✓'
  const cur = props.steps[props.activeStepIndex]
  return cur ? `${cur.moduleId} · ${cur.title}` : 'READY'
})

const moduleStatusMap = computed(() => {
  const map = new Map()
  props.steps.forEach((st, idx) => {
    const prev = map.get(st.moduleId)
    let state = 'queued'
    if (props.finished || idx < props.activeStepIndex) state = 'done'
    else if (idx === props.activeStepIndex) state = 'active'
    if (!prev || state === 'active' || state === 'done') {
      map.set(st.moduleId, { step: st, state })
    }
  })
  return map
})

function nodeState(modId) {
  const entry = moduleStatusMap.value.get(modId)
  if (!entry) return props.finished ? 'bypass' : 'queued'
  return entry.state
}

function nodeBadgeText(modId) {
  const entry = moduleStatusMap.value.get(modId)
  if (!entry) {
    if (!props.finished) return 'STANDBY'
    return modId === 'Q7' ? '未触发兜底' : '免回看直通'
  }
  if (entry.state === 'active') return 'RUNNING…'
  if (entry.state === 'done') {
    if (entry.step.isLiveSkeleton && !entry.step.isLiveReal) return 'DONE ✓'
    const m = entry.step.metric?.split('·')[0]?.trim() || 'DONE'
    return `${m} ✓`
  }
  return 'QUEUED'
}

function nodeSubText(node) {
  const entry = moduleStatusMap.value.get(node.id)
  if (!entry || (entry.step.isLiveSkeleton && !entry.step.isLiveReal)) return node.defaultSub
  const parts = (entry.step.metric || '').split('·')
  return (parts[1] || parts[0] || node.defaultSub).trim()
}

function cubicAt(p0, p1, p2, p3, t) {
  const u = 1 - t
  return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3
}

const wires = computed(() => {
  const byId = new Map(nodes.value.map((n) => [n.id, n]))
  return WIRE_DEFS.map((w) => {
    const a = byId.get(w.from)
    const b = byId.get(w.to)
    let x0, y0, x1, y1, x2, y2, x3, y3

    if (w.kind === 'lr') {
      x0 = a.x + a.w
      y0 = a.y + a.h * 0.5
      x3 = b.x
      y3 = b.y + b.h * 0.5
      const dx = Math.max(32, Math.abs(x3 - x0) * 0.6)
      x1 = x0 + dx; y1 = y0
      x2 = x3 - dx; y2 = y3
    } else if (w.kind === 'col') {
      x0 = a.x + a.w
      y0 = a.y + a.h * 0.5
      x3 = b.x
      y3 = b.y + b.h * 0.5
      x1 = x0 + 30; y1 = y0 + 26
      x2 = x3 - 30; y2 = y3 - 26
    } else if (w.kind === 'review_req') {
      x0 = a.x
      y0 = a.y + a.h * 0.65
      x3 = b.x + b.w
      y3 = b.y + b.h * 0.5
      x1 = x0 - 36; y1 = y0 + 34
      x2 = x3 + 36; y2 = y3 - 18
    } else if (w.kind === 'fallback_down') {
      x0 = a.x + a.w
      y0 = a.y + a.h * 0.68
      x3 = b.x + b.w
      y3 = b.y + b.h * 0.5
      x1 = x0 + 26; y1 = y0 + 24
      x2 = x3 + 26; y2 = y3 - 24
    } else if (w.kind === 'fallback_rev') {
      x0 = a.x
      y0 = a.y + a.h * 0.5
      x3 = b.x + b.w
      y3 = b.y + b.h * 0.5
      x1 = x0 - 20; y1 = y0
      x2 = x3 + 20; y2 = y3
    } else if (w.kind === 'fallback_up') {
      x0 = a.x + a.w * 0.5
      y0 = a.y
      x3 = b.x + b.w * 0.5
      y3 = b.y + b.h
      x1 = x0; y1 = y0 - 12
      x2 = x3; y2 = y3 + 12
    } else {
      x0 = a.x
      y0 = a.y + a.h * 0.5
      x3 = b.x
      y3 = b.y + b.h * 0.5
      x1 = x0 - 34; y1 = y0 - 10
      x2 = x3 - 34; y2 = y3 + 10
    }

    const isReviewWire = w.from === 'Q6' || w.to === 'Q6'
    const isFallbackWire = w.from === 'Q7' || w.to === 'Q7'
    const fromSt = nodeState(w.from)
    const toSt = nodeState(w.to)

    let state = 'idle'
    if ((isFallbackWire && !hasFallbackInRun.value) || (isReviewWire && !hasReviewInRun.value) || (w.id === 'Q5-Q8' && hasFallbackInRun.value)) {
      state = 'bypass'
    } else if (w.id === 'Q6-Q4' && fromSt === 'active') {
      state = 'active'
    } else if (toSt === 'active' && (fromSt === 'done' || (w.id === 'Q5-Q6' && nodeState('Q4') === 'done'))) {
      state = 'active'
    } else if (fromSt === 'done' && (toSt === 'done' || toSt === 'active')) {
      state = 'done'
    }

    let stroke = 'rgba(255, 255, 255, 0.14)'
    let glow = 'rgba(34, 197, 94, 0.22)'
    let orb = '#4ade80'
    if (isFallbackWire && !isReviewWire) {
      stroke = state === 'active' || state === 'done' ? 'rgba(56, 189, 248, 0.82)' : 'rgba(255, 255, 255, 0.08)'
      glow = 'rgba(56, 189, 248, 0.24)'
      orb = '#38bdf8'
    } else if (isReviewWire) {
      stroke = state === 'active' || state === 'done' ? 'rgba(251, 191, 36, 0.82)' : 'rgba(255, 255, 255, 0.09)'
      glow = 'rgba(245, 158, 11, 0.24)'
      orb = '#fbbf24'
    } else if (state === 'active') {
      stroke = '#22c55e'
    } else if (state === 'done') {
      stroke = 'rgba(34, 197, 94, 0.62)'
    }

    return {
      id: w.id,
      d: `M ${x0} ${y0} C ${x1} ${y1}, ${x2} ${y2}, ${x3} ${y3}`,
      pts: [x0, y0, x1, y1, x2, y2, x3, y3],
      state,
      dashed: (isReviewWire && !hasReviewInRun.value) || (isFallbackWire && !hasFallbackInRun.value),
      stroke,
      glow,
      orb
    }
  })
})

function orbAt(wire, idx) {
  const [x0, y0, x1, y1, x2, y2, x3, y3] = wire.pts
  const spd = wire.state === 'active' ? 0.68 : 0.3
  const t = (clock.value * spd + idx * 0.19) % 1
  return {
    x: cubicAt(x0, x1, x2, x3, t),
    y: cubicAt(y0, y1, y2, y3, t)
  }
}

const drag = ref(null)

function computeFit() {
  const el = stageRef.value
  if (!el) return
  const w = el.clientWidth || 620
  const h = el.clientHeight || 280
  const scaleX = (w - 24) / 618
  const scaleY = (h - 44) / 252
  fitScale.value = Number(Math.min(1.04, Math.max(0.76, Math.min(scaleX, scaleY))).toFixed(2))
  pan.x = Math.max(8, Math.round((w - 618 * fitScale.value) / 2))
  pan.y = Math.max(6, Math.round((h - 30 - 252 * fitScale.value) / 2))
}

function resetPositions() {
  nodes.value = BASE_NODES.map((n) => ({ ...n }))
  computeFit()
}

function onStagePointerDown(e) {
  if (e.button !== 0 || drag.value) return
  e.currentTarget.setPointerCapture?.(e.pointerId)
  drag.value = { kind: 'pan', pointerId: e.pointerId, sx: e.clientX, sy: e.clientY, ox: pan.x, oy: pan.y }
}

function onNodePointerDown(e, node) {
  if (e.button !== 0 || drag.value) return
  stageRef.value?.setPointerCapture?.(e.pointerId)
  drag.value = { kind: 'node', pointerId: e.pointerId, node, sx: e.clientX, sy: e.clientY, ox: node.x, oy: node.y, moved: false }
}

function onStagePointerMove(e) {
  const d = drag.value
  if (!d || d.pointerId !== e.pointerId) return
  const dx = e.clientX - d.sx
  const dy = e.clientY - d.sy
  if (d.kind === 'pan') {
    pan.x = d.ox + dx
    pan.y = d.oy + dy
  } else if (d.kind === 'node') {
    if (Math.abs(dx) > 4 || Math.abs(dy) > 4) d.moved = true
    d.node.x = Math.round(d.ox + dx / fitScale.value)
    d.node.y = Math.round(d.oy + dy / fitScale.value)
  }
}

function onStagePointerUp(e) {
  const d = drag.value
  if (!d || d.pointerId !== e.pointerId) return
  drag.value = null
  if (stageRef.value?.hasPointerCapture?.(e.pointerId)) {
    stageRef.value.releasePointerCapture(e.pointerId)
  }
  if (e.type === 'pointerup' && d.kind === 'node' && !d.moved) {
    emit('select-module', d.node.id)
  }
}

onMounted(() => {
  computeFit()
  if (typeof ResizeObserver !== 'undefined' && stageRef.value) {
    resizeObs = new ResizeObserver(computeFit)
    resizeObs.observe(stageRef.value)
  } else {
    window.addEventListener('resize', computeFit)
  }
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)')
  const tick = (now) => {
    clock.value = now * 0.001
    if (!reduce.matches) rafId = requestAnimationFrame(tick)
  }
  rafId = requestAnimationFrame(tick)
})

onBeforeUnmount(() => {
  cancelAnimationFrame(rafId)
  resizeObs?.disconnect()
  window.removeEventListener('resize', computeFit)
})
</script>

<style scoped>
.wsg-shell {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 286px;
  background: #16171a;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  overflow: hidden;
}

.wsg-hud-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 14px;
  background: rgba(11, 12, 14, 0.65);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.06em;
}

.wsg-live {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: #22c55e;
  font-weight: 600;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.wsg-live i {
  width: 6.5px;
  height: 6.5px;
  border-radius: 50%;
  background: #22c55e;
  box-shadow: 0 0 8px #22c55e;
  flex-shrink: 0;
}

.wsg-live i.is-amber {
  background: #fbbf24;
  box-shadow: 0 0 9px #fbbf24;
}

.wsg-live i.is-cyan {
  background: #38bdf8;
  box-shadow: 0 0 9px #38bdf8;
}

.wsg-hud-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.wsg-pan-readout {
  color: rgba(244, 242, 238, 0.58);
  font-variant-numeric: tabular-nums;
}

.wsg-reset-btn {
  height: 22px;
  padding: 0 8px;
  border-radius: 4px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: #1b1d22;
  color: #f4f2ee;
  font-family: var(--font-mono);
  font-size: 9.5px;
  cursor: pointer;
}

.wsg-reset-btn:hover {
  border-color: #22c55e;
  color: #8cf5c0;
}

.wsg-stage {
  position: relative;
  flex: 1;
  min-height: 256px;
  background-color: #16171a;
  background-image: radial-gradient(rgba(255, 255, 255, 0.12) 1.1px, transparent 1.1px);
  background-size: 26px 26px;
  overflow: hidden;
  cursor: grab;
  user-select: none;
  touch-action: pan-y;
}

.wsg-stage.is-panning {
  cursor: grabbing;
}

.wsg-world {
  position: absolute;
  left: 0;
  top: 0;
  width: 618px;
  height: 254px;
  transform-origin: 0 0;
}

.wsg-svg {
  position: absolute;
  left: 0;
  top: 0;
  pointer-events: none;
}

.wsg-svg .is-inactive {
  opacity: 0.35;
}

.wsg-node {
  position: absolute;
  left: 0;
  top: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 2px;
  padding: 7px 11px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.15);
  background: #1b1d22;
  color: #f4f2ee;
  cursor: grab;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.36);
  transition: border-color 0.18s ease, box-shadow 0.18s ease, opacity 0.2s ease, background 0.18s ease;
}

.wsg-node:active {
  cursor: grabbing;
}

.wsg-node.is-bypass {
  opacity: 0.42;
}

.wsg-node.is-done {
  border-color: rgba(34, 197, 94, 0.46);
}

.wsg-node.is-active {
  border-color: #4ade80;
  background: #202724;
  box-shadow: 0 0 0 1px #4ade80, 0 0 22px rgba(34, 197, 94, 0.38);
}

.wsg-node.is-review.is-done,
.wsg-node.is-review.is-active {
  border-color: #fbbf24;
  background: #252018;
  box-shadow: 0 0 20px rgba(245, 158, 11, 0.32);
}

.wsg-node.is-fallback.is-done,
.wsg-node.is-fallback.is-active {
  border-color: #38bdf8;
  background: #17222b;
  box-shadow: 0 0 20px rgba(56, 189, 248, 0.3);
}

.wsg-node.is-selected {
  box-shadow: 0 0 0 1.5px #8cf5c0, 0 10px 24px rgba(0, 0, 0, 0.48);
}

.wsg-pin {
  position: absolute;
  top: 50%;
  width: 6.5px;
  height: 6.5px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.34);
  transform: translateY(-50%);
}

.wsg-node.is-done .wsg-pin,
.wsg-node.is-active .wsg-pin {
  background: #22c55e;
  box-shadow: 0 0 8px rgba(34, 197, 94, 0.85);
}

.wsg-node.is-review.is-done .wsg-pin,
.wsg-node.is-review.is-active .wsg-pin {
  background: #fbbf24;
  box-shadow: 0 0 8px rgba(251, 191, 36, 0.85);
}

.wsg-node.is-fallback.is-done .wsg-pin,
.wsg-node.is-fallback.is-active .wsg-pin {
  background: #38bdf8;
  box-shadow: 0 0 8px rgba(56, 189, 248, 0.85);
}

.wsg-pin--in { left: -3.5px; }
.wsg-pin--out { right: -3.5px; }

.wsg-node__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
}

.wsg-node__id {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  color: #8cf5c0;
}

.wsg-node.is-review .wsg-node__id {
  color: #fde68a;
}

.wsg-node.is-fallback .wsg-node__id {
  color: #7dd3fc;
}

.wsg-node__badge {
  font-family: var(--font-mono);
  font-size: 8.5px;
  padding: 1px 4px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.07);
  color: rgba(244, 242, 238, 0.72);
}

.wsg-node.is-active .wsg-node__badge {
  background: rgba(34, 197, 94, 0.26);
  color: #ffffff;
}

.wsg-node__title {
  font-size: 12px;
  font-weight: 650;
  color: #ffffff;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.wsg-node__sub {
  font-family: var(--font-mono);
  font-size: 9px;
  color: rgba(244, 242, 238, 0.52);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.wsg-hud-bottom {
  position: absolute;
  left: 10px;
  right: 10px;
  bottom: 8px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  pointer-events: none;
}

.wsg-chip {
  padding: 2px 8px;
  border-radius: 5px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  background: rgba(14, 16, 20, 0.88);
  color: rgba(244, 242, 238, 0.76);
  font-family: var(--font-mono);
  font-size: 9px;
}

.wsg-tip {
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: rgba(244, 242, 238, 0.42);
}

@media (max-width: 640px) {
  .wsg-tip {
    display: none;
  }
}
</style>
