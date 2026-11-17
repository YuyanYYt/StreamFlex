<template>
  <div
    ref="layerRef"
    class="danmaku-layer"
    :class="{ 'danmaku-layer--paused': !playing }"
    aria-hidden="true"
  >
    <span
      v-for="item in active"
      :key="item.key"
      class="danmaku-layer__item"
      :class="{ 'danmaku-layer__item--mine': item.mine }"
      :style="{
        top: `${item.top}px`,
        color: item.color,
        animationDuration: `${item.duration}s`
      }"
      @animationend="remove(item.key)"
    >{{ item.content }}</span>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'

const ROW_HEIGHT = 34
const MAX_ROWS = 8
const MAX_ACTIVE = 60

const props = defineProps({
  items: {
    type: Array,
    default: () => []
  },
  currentTime: {
    type: Number,
    default: 0
  },
  playing: {
    type: Boolean,
    default: false
  }
})

const layerRef = ref(null)
const active = ref([])
const rowBusyUntil = []
// Danmaku the viewer just sent is drawn at once, so the timeline must not draw it again.
const shownEarly = new Set()
let lastTime = 0
let sequence = 0

watch(
  () => props.currentTime,
  (time) => {
    const previous = lastTime
    lastTime = time
    // A seek (or the first frame) must not flush everything in between onto the screen.
    if (time < previous || time - previous > 1.5) {
      return
    }
    props.items
      .filter((item) => item.timeSeconds > previous && item.timeSeconds <= time)
      .forEach((item) => {
        if (shownEarly.delete(item.id)) {
          return
        }
        show(item)
      })
  }
)

watch(
  () => props.items,
  (items, previousItems) => {
    if (!previousItems?.length && items.length) {
      lastTime = props.currentTime
    }
  }
)

function show(item) {
  if (active.value.length >= MAX_ACTIVE) {
    return
  }
  const height = layerRef.value?.clientHeight || 360
  const rows = Math.max(1, Math.min(MAX_ROWS, Math.floor((height * 0.6) / ROW_HEIGHT)))
  const now = performance.now()
  let row = 0
  for (let index = 0; index < rows; index += 1) {
    if ((rowBusyUntil[index] || 0) <= now) {
      row = index
      break
    }
    if ((rowBusyUntil[index] || 0) < (rowBusyUntil[row] || 0)) {
      row = index
    }
  }
  // Keep the row busy until the text has fully entered the screen.
  rowBusyUntil[row] = now + 1800 + item.content.length * 90
  sequence += 1
  active.value = [
    ...active.value,
    {
      key: `${item.id}-${sequence}`,
      content: item.content,
      color: item.color || '#ffffff',
      mine: Boolean(item.mine),
      top: 12 + row * ROW_HEIGHT,
      duration: 9 + Math.min(4, item.content.length / 12)
    }
  ]
}

function remove(key) {
  active.value = active.value.filter((item) => item.key !== key)
}

function showNow(item) {
  // Only skip the timeline pass if playback has not already moved beyond it.
  if (item.timeSeconds > lastTime) {
    shownEarly.add(item.id)
  }
  show(item)
}

function clear() {
  active.value = []
  rowBusyUntil.length = 0
  shownEarly.clear()
}

defineExpose({ showNow, clear })
</script>

<style scoped>
.danmaku-layer {
  position: absolute;
  inset: 0;
  overflow: hidden;
  pointer-events: none;
}

.danmaku-layer__item {
  position: absolute;
  left: 100%;
  white-space: nowrap;
  font-size: 1.15rem;
  font-weight: 700;
  line-height: 1.6;
  text-shadow: 0 1px 2px rgba(2, 6, 23, 0.9), 0 0 6px rgba(2, 6, 23, 0.6);
  animation-name: danmaku-travel;
  animation-timing-function: linear;
  animation-fill-mode: forwards;
  will-change: transform;
}

.danmaku-layer__item--mine {
  padding: 0 0.5rem;
  border: 1px solid rgba(255, 255, 255, 0.7);
  border-radius: 999px;
}

.danmaku-layer--paused .danmaku-layer__item {
  animation-play-state: paused;
}

@keyframes danmaku-travel {
  from {
    transform: translateX(0);
  }

  to {
    transform: translateX(calc(-100vw - 100%));
  }
}
</style>
