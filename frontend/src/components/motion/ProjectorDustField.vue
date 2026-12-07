<template>
  <div ref="wrapRef" class="projector-dust" :class="`projector-dust--${variant}`" aria-hidden="true">
    <div v-if="beam" class="projector-dust__beam"></div>
    <canvas ref="canvasRef" class="projector-dust__canvas"></canvas>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps({
  variant: {
    type: String,
    default: 'dark' // 'dark' | 'paper'
  },
  density: {
    type: Number,
    default: 56
  },
  beam: {
    type: Boolean,
    default: true
  }
})

const wrapRef = ref(null)
const canvasRef = ref(null)

let rafId = 0
let inView = false
let resizeObserver = null
let viewObserver = null
let reducedMedia = null
let width = 0
let height = 0
let dpr = 1
let particles = []
let lastScrollY = 0
let scrollDraft = 0
let pointerX = -9999
let pointerY = -9999

function createParticles(count) {
  const list = []
  for (let i = 0; i < count; i++) {
    const depth = Math.random() // 0 = far pinpoint, 1 = near soft bokeh
    list.push({
      x: Math.random() * Math.max(1, width),
      y: Math.random() * Math.max(1, height),
      r: depth > 0.84 ? 2.1 + Math.random() * 2.4 : 0.65 + depth * 1.35,
      vx: (Math.random() - 0.5) * (0.14 + depth * 0.18),
      vy: -(0.08 + Math.random() * 0.22 + depth * 0.14),
      alpha: depth > 0.84 ? 0.08 + Math.random() * 0.1 : 0.16 + Math.random() * 0.34,
      phase: Math.random() * Math.PI * 2,
      phaseSpeed: 0.008 + Math.random() * 0.016,
      depth,
      warm: Math.random() > 0.72
    })
  }
  return list
}

function resize() {
  const wrap = wrapRef.value
  const canvas = canvasRef.value
  if (!wrap || !canvas) return
  const rect = wrap.getBoundingClientRect()
  width = Math.max(1, Math.floor(rect.width))
  height = Math.max(1, Math.floor(rect.height))
  dpr = Math.min(2, window.devicePixelRatio || 1)
  canvas.width = Math.floor(width * dpr)
  canvas.height = Math.floor(height * dpr)
  const targetCount = Math.max(22, Math.min(90, Math.round((width * height) / 19000 * (props.density / 56))))
  if (!particles.length || Math.abs(particles.length - targetCount) > 16) {
    particles = createParticles(targetCount)
  }
}

function render() {
  const canvas = canvasRef.value
  if (!canvas || !inView) {
    rafId = 0
    return
  }
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, width, height)

  scrollDraft *= 0.9
  const isPaper = props.variant === 'paper'

  for (let i = 0; i < particles.length; i++) {
    const p = particles[i]
    p.phase += p.phaseSpeed

    // Gentle air-current drift + vertical scroll draft coupling
    p.x += p.vx + Math.sin(p.phase) * 0.12
    p.y += p.vy - scrollDraft * (0.04 + p.depth * 0.08)

    // Subtle pointer air displacement
    const dx = p.x - pointerX
    const dy = p.y - pointerY
    const distSq = dx * dx + dy * dy
    if (distSq > 1 && distSq < 19600) {
      const dist = Math.sqrt(distSq)
      const force = (1 - dist / 140) * 0.38
      p.x += (dx / dist) * force
      p.y += (dy / dist) * force
    }

    if (p.y < -12) {
      p.y = height + 10
      p.x = Math.random() * width
    } else if (p.y > height + 12) {
      p.y = -10
      p.x = Math.random() * width
    }
    if (p.x < -12) p.x = width + 10
    else if (p.x > width + 12) p.x = -10

    const shimmer = 0.68 + 0.32 * Math.sin(p.phase * 1.7)
    const alpha = p.alpha * shimmer

    ctx.beginPath()
    ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2)
    if (isPaper) {
      ctx.fillStyle = p.warm
        ? `rgba(22, 163, 74, ${(alpha * 0.42).toFixed(3)})`
        : `rgba(17, 18, 20, ${(alpha * 0.24).toFixed(3)})`
    } else if (p.depth > 0.84) {
      // Soft out-of-focus foreground bokeh mote
      const grad = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r * 1.8)
      const tint = p.warm ? '134, 239, 172' : '244, 242, 238'
      grad.addColorStop(0, `rgba(${tint}, ${(alpha * 0.85).toFixed(3)})`)
      grad.addColorStop(1, `rgba(${tint}, 0)`)
      ctx.fillStyle = grad
      ctx.arc(p.x, p.y, p.r * 1.8, 0, Math.PI * 2)
    } else {
      ctx.fillStyle = p.warm
        ? `rgba(187, 247, 208, ${(alpha * 0.78).toFixed(3)})`
        : `rgba(244, 242, 238, ${alpha.toFixed(3)})`
    }
    ctx.fill()
  }

  rafId = requestAnimationFrame(render)
}

function startLoop() {
  if (!rafId && inView && !reducedMedia?.matches) {
    rafId = requestAnimationFrame(render)
  }
}

function stopLoop() {
  if (rafId) {
    cancelAnimationFrame(rafId)
    rafId = 0
  }
}

function handleScroll() {
  const y = window.scrollY || 0
  const delta = y - lastScrollY
  lastScrollY = y
  scrollDraft = Math.max(-18, Math.min(18, scrollDraft + delta * 0.16))
}

function handlePointerMove(event) {
  if (!inView || !wrapRef.value) return
  const rect = wrapRef.value.getBoundingClientRect()
  pointerX = event.clientX - rect.left
  pointerY = event.clientY - rect.top
}

function handlePointerLeave() {
  pointerX = -9999
  pointerY = -9999
}

onMounted(() => {
  lastScrollY = window.scrollY || 0
  reducedMedia = window.matchMedia('(prefers-reduced-motion: reduce)')
  resize()

  if (typeof ResizeObserver !== 'undefined' && wrapRef.value) {
    resizeObserver = new ResizeObserver(resize)
    resizeObserver.observe(wrapRef.value)
  }

  if (typeof IntersectionObserver !== 'undefined' && wrapRef.value) {
    viewObserver = new IntersectionObserver((entries) => {
      inView = Boolean(entries[0]?.isIntersecting)
      if (inView) startLoop()
      else stopLoop()
    }, { rootMargin: '120px 0px' })
    viewObserver.observe(wrapRef.value)
  } else {
    inView = true
    startLoop()
  }

  window.addEventListener('scroll', handleScroll, { passive: true })
  window.addEventListener('pointermove', handlePointerMove, { passive: true })
  document.documentElement.addEventListener('mouseleave', handlePointerLeave)
})

onBeforeUnmount(() => {
  stopLoop()
  resizeObserver?.disconnect()
  viewObserver?.disconnect()
  window.removeEventListener('scroll', handleScroll)
  window.removeEventListener('pointermove', handlePointerMove)
  document.documentElement.removeEventListener('mouseleave', handlePointerLeave)
})
</script>

<style scoped>
.projector-dust {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
  z-index: 1;
}

.projector-dust__beam {
  position: absolute;
  top: -18%;
  left: 50%;
  width: min(1100px, 92vw);
  height: 85%;
  transform: translateX(-50%) rotate(-7deg);
  background: conic-gradient(
    from 168deg at 50% 0%,
    transparent 0deg,
    rgba(244, 242, 238, 0.032) 14deg,
    rgba(34, 197, 94, 0.026) 24deg,
    rgba(244, 242, 238, 0.036) 34deg,
    transparent 50deg
  );
  filter: blur(36px);
  opacity: 0.9;
}

.projector-dust--paper .projector-dust__beam {
  display: none;
}

.projector-dust__canvas {
  display: block;
  width: 100%;
  height: 100%;
}

@media (prefers-reduced-motion: reduce) {
  .projector-dust__canvas {
    display: none;
  }
}
</style>
