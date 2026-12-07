<template>
  <header class="thesis-hero" @pointermove="onPointerMove" @pointerleave="onPointerLeave">
    <canvas ref="canvasRef" class="thesis-hero__canvas" aria-hidden="true"></canvas>
    <div class="thesis-hero__vignette" aria-hidden="true"></div>

    <div class="sec-wrap thesis-hero__inner">
      <div class="thesis-hero__top-bar">
        <div class="thesis-hero__badges">
          <span class="status-pill" :class="backendOnline ? 'status-pill--live' : 'status-pill--offline'">
            <span class="status-dot" :class="{ 'is-standby': !backendOnline }"></span>
            {{ backendOnline ? 'AGENT & PGVECTOR · ONLINE' : 'REPLAY TELEMETRY · READY' }}
          </span>
          <span class="status-pill">{{ meta.code }}</span>
          <span v-if="activeNodeId" class="status-pill" :class="`status-pill--${activeTone}`">
            ACTIVE MODULE // {{ activeNodeId }} · {{ activeModuleName }}
          </span>
        </div>

        <div class="thesis-hero__actions">
          <button type="button" class="hero-tool-btn" @click="$emit('open-diagram', 'full')">
            <i class="fa-solid fa-diagram-project"></i>
            <span>论文原版全展开总图</span>
          </button>
          <button type="button" class="hero-tool-btn" @click="$emit('open-diagram', 'overview')">
            <i class="fa-solid fa-layer-group"></i>
            <span>00 系统总览原图</span>
          </button>
        </div>
      </div>

      <div class="thesis-hero__headline">
        <div class="thesis-hero__copy">
          <p class="thesis-hero__kicker">OPTICAL ARCHITECTURE LAB // GRADUATION THESIS SHOWCASE</p>
          <h1>{{ meta.title }}</h1>
          <p class="thesis-hero__sub">{{ meta.subtitle }}</p>
        </div>

        <div class="thesis-hero__telemetry-grid" role="list" aria-label="系统核心技术指标">
          <div v-for="item in meta.metrics" :key="item.label" class="telemetry-cell" role="listitem">
            <span class="telemetry-cell__label">{{ item.label }}</span>
            <strong class="telemetry-cell__value">{{ item.value }}</strong>
            <small class="telemetry-cell__sub">{{ item.sub }}</small>
          </div>
        </div>
      </div>

      <nav class="thesis-hero__deck" aria-label="实验室分区导航">
        <button
          v-for="tab in sections"
          :key="tab.id"
          type="button"
          class="deck-nav-btn"
          :class="{ 'is-active': activeSection === tab.id }"
          @click="$emit('navigate', tab.id)"
        >
          <span class="deck-nav-btn__idx">{{ tab.index }}</span>
          <span class="deck-nav-btn__text">
            <strong>{{ tab.title }}</strong>
            <small>{{ tab.hint }}</small>
          </span>
        </button>
      </nav>
    </div>
  </header>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ARCHITECTURE_MODULES, THESIS_META } from './thesisArchitectureData'

const props = defineProps({
  activeNodeId: { type: String, default: 'Q3' },
  activeSection: { type: String, default: 'workbench' },
  backendOnline: { type: Boolean, default: true }
})

defineEmits(['navigate', 'open-diagram'])

const meta = THESIS_META
const sections = [
  { id: 'workbench', index: '01', title: '实片在线推理与流水线追踪', hint: 'Live 8090 在线问答 · 实测回放 · 跳帧复核' },
  { id: 'blueprint', index: '02', title: '交互信号数据流图与时序图', hint: 'SIGNAL WIRE 曲线节点拖拽 · 六生命线时序推演' },
  { id: 'analytics', index: '03', title: '各阶段耗时与模块消融分析', hint: '链路耗时解剖 · 双槽防挤占 · 阈值标定' }
]

const activeModule = computed(() => ARCHITECTURE_MODULES[props.activeNodeId] || null)
const activeModuleName = computed(() => activeModule.value?.name || '三阀门就绪')
const activeTone = computed(() => activeModule.value?.tone || 'online')

const canvasRef = ref(null)
let rafId = 0
let pulseEnergy = 0.65
let pulseColor = [34, 197, 94]
const pointer = { x: 0.5, y: 0.45, active: false }

const TONE_RGB = {
  offline: [56, 189, 248],
  online: [34, 197, 94],
  review: [245, 158, 11]
}

watch(
  () => props.activeNodeId,
  (id) => {
    const tone = ARCHITECTURE_MODULES[id]?.tone || 'online'
    pulseColor = TONE_RGB[tone] || TONE_RGB.online
    pulseEnergy = 1.0
  }
)

function onPointerMove(e) {
  const rect = e.currentTarget.getBoundingClientRect()
  pointer.x = (e.clientX - rect.left) / Math.max(1, rect.width)
  pointer.y = (e.clientY - rect.top) / Math.max(1, rect.height)
  pointer.active = true
}

function onPointerLeave() {
  pointer.active = false
}

onMounted(() => {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)')

  const resize = () => {
    const dpr = Math.min(window.devicePixelRatio || 1, 1.75)
    const rect = canvas.parentElement.getBoundingClientRect()
    canvas.width = Math.max(1, Math.floor(rect.width * dpr))
    canvas.height = Math.max(1, Math.floor(rect.height * dpr))
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  }

  resize()
  window.addEventListener('resize', resize)

  const render = (now) => {
    const t = now * 0.001
    const w = canvas.clientWidth
    const h = canvas.clientHeight
    ctx.clearRect(0, 0, w, h)

    pulseEnergy = Math.max(0.18, pulseEnergy * 0.985)
    const [cr, cg, cb] = pulseColor

    // Subtle precision coordinate grid
    const step = 36
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.028)'
    ctx.lineWidth = 1
    ctx.beginPath()
    for (let x = (step / 2) % step; x < w; x += step) {
      ctx.moveTo(x, 0)
      ctx.lineTo(x, h)
    }
    for (let y = (step / 2) % step; y < h; y += step) {
      ctx.moveTo(0, y)
      ctx.lineTo(w, y)
    }
    ctx.stroke()

    // 3 Harmonic signal waves representing the 3 architectural swimlanes (Offline / Online / Review)
    const lanes = [
      { yFrac: 0.28, amp: 14, freq: 0.0085, speed: 1.15, rgb: [56, 189, 248], alpha: 0.22 },
      { yFrac: 0.52, amp: 19, freq: 0.0068, speed: -1.55, rgb: [cr, cg, cb], alpha: 0.28 + pulseEnergy * 0.28 },
      { yFrac: 0.76, amp: 12, freq: 0.0105, speed: 0.92, rgb: [245, 158, 11], alpha: 0.16 }
    ]

    const px = pointer.active ? pointer.x * w : w * 0.62
    const py = pointer.active ? pointer.y * h : h * 0.48

    for (const lane of lanes) {
      ctx.beginPath()
      const baseY = h * lane.yFrac
      for (let x = 0; x <= w; x += 8) {
        const dx = x - px
        const dy = baseY - py
        const dist = Math.sqrt(dx * dx + dy * dy)
        const lensBoost = pointer.active ? Math.exp(-dist / 190) * 18 : 0
        const y =
          baseY +
          Math.sin(x * lane.freq + t * lane.speed) * (lane.amp + lensBoost + pulseEnergy * 8) +
          Math.cos(x * lane.freq * 2.1 - t * lane.speed * 0.7) * 5
        if (x === 0) ctx.moveTo(x, y)
        else ctx.lineTo(x, y)
      }
      ctx.strokeStyle = `rgba(${lane.rgb[0]}, ${lane.rgb[1]}, ${lane.rgb[2]}, ${lane.alpha.toFixed(3)})`
      ctx.lineWidth = 1.35
      ctx.stroke()
    }

    // Travelling telemetry packets along the active wave
    for (let i = 0; i < 6; i++) {
      const prog = ((t * 0.16 + i / 6) % 1)
      const x = prog * w
      const baseY = h * 0.52
      const y =
        baseY +
        Math.sin(x * 0.0068 - t * 1.55) * (19 + pulseEnergy * 8) +
        Math.cos(x * 0.0142 + t * 1.08) * 5
      ctx.fillStyle = `rgba(${cr}, ${cg}, ${cb}, ${(0.45 + pulseEnergy * 0.4).toFixed(2)})`
      ctx.fillRect(x - 2, y - 2, 4, 4)
    }

    if (!reduceMotion.matches) {
      rafId = requestAnimationFrame(render)
    }
  }

  rafId = requestAnimationFrame(render)

  onBeforeUnmount(() => {
    cancelAnimationFrame(rafId)
    window.removeEventListener('resize', resize)
  })
})
</script>

<style scoped>
.thesis-hero {
  position: relative;
  padding: 96px 24px 30px;
  background:
    radial-gradient(ellipse 75% 55% at 72% 16%, rgba(34, 197, 94, 0.09), transparent 68%),
    radial-gradient(ellipse 55% 50% at 14% 25%, rgba(56, 189, 248, 0.07), transparent 65%),
    #0b0c0f;
  border-bottom: 1px solid rgba(255, 255, 255, 0.09);
  overflow: hidden;
  isolation: isolate;
}

.thesis-hero__canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  z-index: 0;
  pointer-events: none;
}

.thesis-hero__vignette {
  position: absolute;
  inset: 0;
  z-index: 1;
  pointer-events: none;
  background: linear-gradient(180deg, rgba(11, 12, 15, 0.45) 0%, rgba(11, 12, 15, 0.1) 50%, #0e1014 100%);
}

.thesis-hero__inner {
  position: relative;
  z-index: 2;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.thesis-hero__top-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.thesis-hero__badges {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 26px;
  padding: 0 10px;
  border-radius: 5px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(18, 20, 25, 0.85);
  color: rgba(244, 242, 238, 0.76);
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0.06em;
}

.status-pill--live {
  border-color: rgba(74, 222, 128, 0.36);
  color: #bbf7d0;
  background: rgba(16, 42, 28, 0.55);
}

.status-pill--offline {
  border-color: rgba(56, 189, 248, 0.42);
  color: #bae6fd;
  background: rgba(14, 38, 56, 0.62);
}

.status-pill--online {
  border-color: rgba(74, 222, 128, 0.42);
  color: #bbf7d0;
  background: rgba(16, 44, 29, 0.62);
}

.status-pill--review {
  border-color: rgba(245, 158, 11, 0.48);
  color: #fde68a;
  background: rgba(56, 36, 10, 0.68);
}

.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #22c55e;
  box-shadow: 0 0 10px #22c55e;
}

.status-dot.is-standby {
  background: #38bdf8;
  box-shadow: 0 0 10px #38bdf8;
}

.thesis-hero__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.hero-tool-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 30px;
  padding: 0 12px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.15);
  background: rgba(22, 24, 30, 0.88);
  color: rgba(244, 242, 238, 0.88);
  font-family: var(--font-mono);
  font-size: 11.5px;
  cursor: pointer;
  transition: border-color 0.18s ease, background 0.18s ease, color 0.18s ease, transform 0.18s ease;
}

.hero-tool-btn:hover {
  border-color: rgba(140, 245, 192, 0.55);
  background: rgba(28, 34, 40, 0.96);
  color: #ffffff;
  transform: translateY(-1px);
}

.thesis-hero__headline {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  gap: 24px;
  align-items: end;
}

.thesis-hero__kicker {
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: #8cf5c0;
  margin-bottom: 10px;
}

.thesis-hero__copy h1 {
  font-family: var(--font-display);
  font-size: clamp(24px, 2.55vw, 36px);
  font-weight: 650;
  line-height: 1.18;
  letter-spacing: -0.025em;
  color: #f6f5f1;
  margin-bottom: 10px;
}

.thesis-hero__sub {
  font-size: 13.5px;
  line-height: 1.65;
  color: rgba(244, 242, 238, 0.64);
  max-width: 68ch;
}

.thesis-hero__telemetry-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 8px;
}

.telemetry-cell {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 11px 12px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.09);
  background: rgba(17, 19, 24, 0.84);
  min-height: 82px;
}

.telemetry-cell__label {
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: rgba(244, 242, 238, 0.48);
}

.telemetry-cell__value {
  font-family: var(--font-mono);
  font-size: 17px;
  font-weight: 650;
  color: #f4f2ee;
  font-variant-numeric: tabular-nums;
  margin: 4px 0 2px;
}

.telemetry-cell__sub {
  font-size: 10.5px;
  line-height: 1.35;
  color: rgba(140, 245, 192, 0.76);
}

.thesis-hero__deck {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  padding-top: 4px;
}

.deck-nav-btn {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 11px 14px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.09);
  background: rgba(18, 20, 26, 0.78);
  color: rgba(244, 242, 238, 0.78);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.2s ease, background 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
}

.deck-nav-btn:hover {
  border-color: rgba(255, 255, 255, 0.24);
  background: rgba(24, 27, 34, 0.92);
  transform: translateY(-1px);
}

.deck-nav-btn.is-active {
  border-color: rgba(74, 222, 128, 0.52);
  background: linear-gradient(135deg, rgba(20, 48, 33, 0.72), rgba(18, 22, 28, 0.94));
  box-shadow: 0 10px 26px rgba(0, 0, 0, 0.35), inset 0 0 0 1px rgba(140, 245, 192, 0.14);
  color: #ffffff;
}

.deck-nav-btn__idx {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(10, 12, 16, 0.75);
  font-family: var(--font-mono);
  font-size: 11.5px;
  font-weight: 600;
  color: #8cf5c0;
  flex-shrink: 0;
}

.deck-nav-btn__text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.deck-nav-btn__text strong {
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.deck-nav-btn__text small {
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: rgba(244, 242, 238, 0.5);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

@media (max-width: 1180px) {
  .thesis-hero__headline {
    grid-template-columns: 1fr;
  }
  .thesis-hero__telemetry-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .thesis-hero__deck {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 680px) {
  .thesis-hero {
    padding: 86px 16px 22px;
  }
  .thesis-hero__telemetry-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .thesis-hero__deck {
    grid-template-columns: 1fr;
  }
}
</style>
