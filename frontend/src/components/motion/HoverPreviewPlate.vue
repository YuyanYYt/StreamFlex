<template>
  <Teleport to="body">
    <div
      v-if="enabled && items.length"
      ref="plateRef"
      class="hover-preview-plate"
      :class="{ 'is-active': activeIndex >= 0 }"
      aria-hidden="true"
    >
      <div class="hover-preview-plate__hud">
        <span>REEL // {{ String(Math.max(1, displayIndex + 1)).padStart(2, '0') }}</span>
        <span v-if="currentItem?.quality">{{ currentItem.quality }}</span>
      </div>
      <div class="hover-preview-plate__viewport">
        <span class="hover-preview-plate__sprockets hover-preview-plate__sprockets--left" aria-hidden="true"></span>
        <div
          class="hover-preview-plate__reel"
          :style="{ transform: `translate3d(0, -${displayIndex * 100}%, 0)` }"
        >
          <div v-for="film in items" :key="film.id" class="hover-preview-plate__slide">
            <img :src="archivePoster(film)" alt="" decoding="async">
          </div>
        </div>
        <span class="hover-preview-plate__sheen" aria-hidden="true"></span>
        <span class="hover-preview-plate__sprockets hover-preview-plate__sprockets--right" aria-hidden="true"></span>
      </div>
      <div class="hover-preview-plate__foot">
        <strong>{{ currentItem?.title }}</strong>
        <span v-if="currentItem?.rating != null">★ {{ Number(currentItem.rating).toFixed(1) }}</span>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({
  items: {
    type: Array,
    default: () => []
  },
  activeIndex: {
    type: Number,
    default: -1
  },
  pointerX: {
    type: Number,
    default: 0
  },
  pointerY: {
    type: Number,
    default: 0
  }
})

const plateRef = ref(null)
const enabled = ref(false)
const displayIndex = ref(0)
const currentItem = computed(() => props.items[displayIndex.value] || props.items[0] || null)

let rx = 0, ry = 0, vx = 0, vy = 0
let initialized = false
let rafId = 0
let fineMedia, reducedMedia

watch(() => props.activeIndex, (idx) => {
  if (idx >= 0 && idx < props.items.length) {
    displayIndex.value = idx
    if (!initialized) {
      rx = props.pointerX + 26
      ry = props.pointerY - 96
      initialized = true
    }
    wake()
  }
})

watch(() => [props.pointerX, props.pointerY], () => {
  if (props.activeIndex >= 0) wake()
})

function step() {
  const width = 268
  const height = 198
  const maxX = Math.max(16, window.innerWidth - width - 20)
  const maxY = Math.max(72, window.innerHeight - height - 20)
  const targetX = Math.min(maxX, Math.max(16, props.pointerX + 28))
  const targetY = Math.min(maxY, Math.max(72, props.pointerY - height * 0.5))

  vx = (vx + (targetX - rx) * 0.18) * 0.74
  vy = (vy + (targetY - ry) * 0.18) * 0.74
  rx += vx
  ry += vy

  const tilt = Math.max(-5.5, Math.min(5.5, vx * 0.16))
  if (plateRef.value) {
    plateRef.value.style.transform = `translate3d(${rx.toFixed(1)}px, ${ry.toFixed(1)}px, 0) rotate(${tilt.toFixed(2)}deg) scale(${props.activeIndex >= 0 ? 1 : 0.92})`
  }

  if (props.activeIndex >= 0 || Math.hypot(targetX - rx, targetY - ry) > 0.3) {
    rafId = requestAnimationFrame(step)
  } else {
    rafId = 0
  }
}

function wake() {
  if (!rafId && enabled.value) {
    rafId = requestAnimationFrame(step)
  }
}

function syncCapability() {
  enabled.value = Boolean(fineMedia?.matches && !reducedMedia?.matches)
  if (!enabled.value) {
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
})

onBeforeUnmount(() => {
  cancelAnimationFrame(rafId)
  fineMedia?.removeEventListener('change', syncCapability)
  reducedMedia?.removeEventListener('change', syncCapability)
})
</script>

<style scoped>
.hover-preview-plate {
  position: fixed;
  top: 0;
  left: 0;
  z-index: 560;
  width: 268px;
  pointer-events: none;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 10px;
  background: #141519;
  color: #f4f2ee;
  box-shadow: 0 26px 64px rgba(0, 0, 0, 0.48);
  opacity: 0;
  transition: opacity 0.22s ease;
  will-change: transform, opacity;
}

.hover-preview-plate.is-active {
  opacity: 1;
}

.hover-preview-plate__hud {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 7px 11px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
  font: 600 9.5px/1.2 var(--font-mono);
  letter-spacing: 0.07em;
  color: var(--green);
}

.hover-preview-plate__viewport {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  overflow: hidden;
  background: #0b0c0e;
}

.hover-preview-plate__sprockets {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 10px;
  z-index: 2;
  background-color: rgba(11, 12, 14, 0.72);
  background-image: repeating-linear-gradient(
    180deg,
    transparent 0 5px,
    rgba(244, 242, 238, 0.42) 5px 8px,
    transparent 8px 13px
  );
  background-size: 4px 100%;
  background-position: center;
  background-repeat: no-repeat;
}

.hover-preview-plate__sprockets--left { left: 0; }
.hover-preview-plate__sprockets--right { right: 0; }

.hover-preview-plate__sheen {
  position: absolute;
  inset: 0;
  z-index: 1;
  background: linear-gradient(125deg, rgba(255, 255, 255, 0.14) 0%, transparent 42%, rgba(34, 197, 94, 0.06) 100%);
  pointer-events: none;
}

.hover-preview-plate__reel {
  width: 100%;
  height: 100%;
  transition: transform 0.46s cubic-bezier(0.22, 1, 0.36, 1);
}

.hover-preview-plate__slide {
  width: 100%;
  height: 100%;
}

.hover-preview-plate__slide img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.hover-preview-plate__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 11px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  font-size: 12px;
}

.hover-preview-plate__foot strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--font-display);
  font-weight: 600;
}

.hover-preview-plate__foot span {
  flex-shrink: 0;
  color: #4ade80;
  font: 600 10.5px/1 var(--font-mono);
}
</style>
