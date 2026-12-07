<template>
  <button
    ref="arena"
    class="slicer-arena"
    type="button"
    :aria-label="`查看《${media.title}》海报，按左右方向键移动切片，按空格切换完整画面`"
    :aria-pressed="expanded"
    @pointermove="point"
    @pointerdown="hold"
    @pointerup="release"
    @pointercancel="release"
    @keydown.left.stop.prevent="moveBy(-.06)"
    @keydown.right.stop.prevent="moveBy(.06)"
    @keydown.space.stop
    @click="toggleFromKeyboard"
  >
    <span class="arena-layer arena-blueprint" aria-hidden="true">
      <span class="bp-crosshair-tl">{{ media.year }}<br>ARCHIVE PRINT</span>
      <span class="bp-crosshair-br">{{ media.region }}<br>{{ media.quality }}</span>
      <span class="arena-top"><span>FILM BLUEPRINT // POSTER STUDY</span><span>GRID 40PX</span></span>
      <strong class="arena-big-title">{{ media.title }}</strong>
      <span class="arena-bot"><span>移动指针扫描 · 按住展开海报</span><span>{{ media.duration }}</span></span>
    </span>
    <span ref="reality" class="arena-layer arena-reality" aria-hidden="true">
      <span class="reality-media"><img :src="archivePoster(media)" alt="" loading="lazy"></span>
      <span class="reality-scrim"></span>
      <span class="arena-top"><span class="arena-hud-pill">POSTER LAYER // SWEEP TO SLICE</span><span class="arena-hud-pill" ref="percent">32%</span></span>
      <strong class="arena-big-title">{{ media.title }}</strong>
      <span class="arena-bot"><span>{{ media.subtitle }}</span><span>{{ media.year }}</span></span>
    </span>
    <canvas ref="laser" class="arena-laser" aria-hidden="true"></canvas>
  </button>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
import { onMounted, onBeforeUnmount, ref } from 'vue'
defineProps({ media: { type: Object, required: true } })
const arena = ref(null)
const reality = ref(null)
const percent = ref(null)
const laser = ref(null)
const expanded = ref(false)
let sx = .54, tx = .54, shw = .16, thw = .16
let resize, motion, frame

// fo9c/fo9c.me works.html "Blueprint vs. Reality Diagonal Laser Slicer".
// The original damped clipping planes are also controllable by keyboard.
function render() {
  cancelAnimationFrame(frame)
  if (!arena.value || !reality.value || !percent.value || !laser.value || !motion) return
  const w = arena.value.clientWidth, h = arena.value.clientHeight
  if (!w || !h) return
  const settled = motion.matches || (Math.abs(tx - sx) + Math.abs(thw - shw) < .0004)
  sx += (tx - sx) * (settled ? 1 : .12)
  shw += (thw - shw) * (settled ? 1 : .1)
  const tl = (sx - shw + .09) * 100, tr = (sx + shw + .09) * 100
  const bl = (sx - shw - .09) * 100, br = (sx + shw - .09) * 100
  reality.value.style.clipPath = `polygon(${tl}% 0%, ${tr}% 0%, ${br}% 100%, ${bl}% 100%)`
  percent.value.textContent = `${Math.min(100, Math.round(shw * 200))}%`
  const element = laser.value
  if (element.width !== w || element.height !== h) { element.width = w; element.height = h }
  const pen = element.getContext('2d')
  if (pen) {
    pen.clearRect(0, 0, w, h)
    if (shw < .95) {
      pen.save()
      pen.strokeStyle = pen.fillStyle = '#22C55E'
      pen.lineWidth = 1.8
      pen.shadowColor = 'rgba(34,197,94,.7)'
      pen.shadowBlur = 10
      pen.beginPath()
      pen.moveTo(tl / 100 * w, 0); pen.lineTo(bl / 100 * w, h)
      pen.moveTo(tr / 100 * w, 0); pen.lineTo(br / 100 * w, h)
      pen.stroke()
      for (let k = 1; k < 5; k++) {
        const ratio = k / 5
        pen.fillRect((tl + (bl - tl) * ratio) / 100 * w - 4, ratio * h - .5, 8, 1)
        pen.fillRect((tr + (br - tr) * ratio) / 100 * w - 4, ratio * h - .5, 8, 1)
      }
      pen.restore()
    }
  }
  if (!settled) frame = requestAnimationFrame(render)
}

function moveBy(step) { tx = Math.max(.05, Math.min(.95, tx + step)); render() }
function point(event) {
  if (!arena.value) return
  const bounds = arena.value.getBoundingClientRect()
  tx = Math.max(.05, Math.min(.95, (event.clientX - bounds.left) / Math.max(1, bounds.width)))
  render()
}
function hold(event) {
  arena.value.setPointerCapture(event.pointerId)
  expanded.value = true
  thw = 1.15
  point(event)
}
function release() { expanded.value = false; thw = .16; render() }
function toggleFromKeyboard(event) {
  if (event.detail !== 0) return
  expanded.value = !expanded.value
  thw = expanded.value ? 1.15 : .16
  render()
}
onMounted(() => {
  motion = window.matchMedia('(prefers-reduced-motion: reduce)')
  resize = new ResizeObserver(render)
  resize.observe(arena.value)
  render()
})
onBeforeUnmount(() => { resize?.disconnect(); cancelAnimationFrame(frame) })
</script>

<style scoped src="./poster-slicer.css"></style>
