<template>
  <Teleport to="body">
    <div
      v-if="enabled"
      ref="reticleRef"
      class="cinema-cursor"
      :class="[
        `cinema-cursor--${mode}`,
        { 'is-visible': visible, 'is-pressed': pressed }
      ]"
      aria-hidden="true"
    >
      <span class="cinema-cursor__ring">
        <span v-if="label" class="cinema-cursor__label">{{ label }}</span>
      </span>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const reticleRef = ref(null)
const enabled = ref(false)
const visible = ref(false)
const pressed = ref(false)
const mode = ref('default')

const LABELS = {
  play: 'PLAY ↗',
  seek: '▶ SEEK',
  scan: '↔ SCAN',
  inspect: 'VIEW +'
}
const label = computed(() => LABELS[mode.value] || '')

let tx = -100, ty = -100
let rx = -100, ry = -100
let vx = 0, vy = 0
let rafId = 0
let fineMedia, reducedMedia

function resolveCursorMode(target) {
  if (!(target instanceof Element)) return 'hidden'
  if (target.closest('video, input, textarea, select, dialog[open], .floating-ai__panel, .floating-ai__bubble, #js-ab-viewport')) {
    return 'hidden'
  }
  const explicit = target.closest('[data-cursor]')?.getAttribute('data-cursor')
  if (explicit) return explicit
  if (target.closest('.slicer-arena, .split-lens-frame')) return 'scan'
  if (target.closest('.media-card__visual, .shutter-blade, .chart-row, .history-card__poster')) return 'play'
  if (target.closest('.archive-row')) return 'inspect'
  if (target.closest('a, button, summary, [role="button"]')) return 'interactive'
  return 'default'
}

function step() {
  const stiffness = 0.22
  const damping = 0.72
  vx = (vx + (tx - rx) * stiffness) * damping
  vy = (vy + (ty - ry) * stiffness) * damping
  rx += vx
  ry += vy

  const el = reticleRef.value
  if (el) {
    const speed = Math.min(14, Math.hypot(vx, vy))
    const squeeze = mode.value === 'default' ? 1 + speed * 0.012 : 1
    el.style.transform = `translate3d(${rx.toFixed(2)}px, ${ry.toFixed(2)}px, 0) scale(${squeeze.toFixed(3)})`
  }

  if (Math.hypot(tx - rx, ty - ry) > 0.15 || Math.hypot(vx, vy) > 0.08) {
    rafId = requestAnimationFrame(step)
  } else {
    rx = tx
    ry = ty
    rafId = 0
  }
}

function wake() {
  if (!rafId && enabled.value) {
    rafId = requestAnimationFrame(step)
  }
}

function handlePointerMove(event) {
  if (event.pointerType && event.pointerType !== 'mouse') {
    visible.value = false
    return
  }
  tx = event.clientX
  ty = event.clientY
  if (!visible.value) {
    rx = tx
    ry = ty
  }
  const nextMode = resolveCursorMode(event.target)
  if (nextMode === 'hidden') {
    visible.value = false
    return
  }
  mode.value = nextMode
  visible.value = true
  wake()
}

function handlePointerDown() { pressed.value = true }
function handlePointerUp() { pressed.value = false }
function handlePointerLeave() { visible.value = false }

function syncCapability() {
  enabled.value = Boolean(fineMedia?.matches && !reducedMedia?.matches)
  if (!enabled.value) {
    visible.value = false
    cancelAnimationFrame(rafId)
    rafId = 0
  }
}

onMounted(() => {
  fineMedia = window.matchMedia('(pointer: fine) and (hover: hover)')
  reducedMedia = window.matchMedia('(prefers-reduced-motion: reduce)')
  syncCapability()
  fineMedia.addEventListener('change', syncCapability)
  reducedMedia.addEventListener('change', syncCapability)
  window.addEventListener('pointermove', handlePointerMove, { passive: true })
  window.addEventListener('pointerdown', handlePointerDown, { passive: true })
  window.addEventListener('pointerup', handlePointerUp, { passive: true })
  document.documentElement.addEventListener('mouseleave', handlePointerLeave)
})

onBeforeUnmount(() => {
  cancelAnimationFrame(rafId)
  fineMedia?.removeEventListener('change', syncCapability)
  reducedMedia?.removeEventListener('change', syncCapability)
  window.removeEventListener('pointermove', handlePointerMove)
  window.removeEventListener('pointerdown', handlePointerDown)
  window.removeEventListener('pointerup', handlePointerUp)
  document.documentElement.removeEventListener('mouseleave', handlePointerLeave)
})
</script>

<style scoped>
.cinema-cursor {
  position: fixed;
  top: 0;
  left: 0;
  z-index: 590;
  pointer-events: none;
  opacity: 0;
  transition: opacity 0.2s ease;
  will-change: transform, opacity;
}

.cinema-cursor.is-visible {
  opacity: 1;
}

.cinema-cursor__ring {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  margin-left: -13px;
  margin-top: -13px;
  border-radius: 999px;
  border: 1px solid rgba(34, 197, 94, 0.62);
  background: rgba(22, 23, 26, 0.08);
  box-shadow: 0 0 14px rgba(34, 197, 94, 0.18);
  transition:
    width 0.24s cubic-bezier(0.22, 1, 0.36, 1),
    height 0.24s cubic-bezier(0.22, 1, 0.36, 1),
    margin 0.24s cubic-bezier(0.22, 1, 0.36, 1),
    background 0.2s ease,
    border-color 0.2s ease,
    transform 0.14s ease;
}

.cinema-cursor.is-pressed .cinema-cursor__ring {
  transform: scale(0.86);
}

.cinema-cursor--interactive .cinema-cursor__ring {
  width: 38px;
  height: 38px;
  margin-left: -19px;
  margin-top: -19px;
  border-color: rgba(34, 197, 94, 0.85);
  background: rgba(34, 197, 94, 0.1);
}

.cinema-cursor--play .cinema-cursor__ring,
.cinema-cursor--seek .cinema-cursor__ring,
.cinema-cursor--scan .cinema-cursor__ring,
.cinema-cursor--inspect .cinema-cursor__ring {
  width: 78px;
  height: 28px;
  margin-left: 14px;
  margin-top: -14px;
  border-color: rgba(34, 197, 94, 0.68);
  background: rgba(16, 17, 20, 0.92);
  backdrop-filter: blur(10px);
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.38);
}

.cinema-cursor__label {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #f4f2ee;
  font: 700 9.5px/1 var(--font-mono);
  letter-spacing: 0.08em;
  white-space: nowrap;
}

.cinema-cursor__label::before {
  content: '';
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--green);
  box-shadow: 0 0 6px rgba(34, 197, 94, 0.9);
}
</style>
