<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="td-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="论文架构原图高清预览"
      @click.self="$emit('close')"
    >
      <div class="td-modal">
        <header class="td-modal__head">
          <div class="td-modal__tabs">
            <button
              type="button"
              class="td-tab"
              :class="{ 'is-active': diagramType === 'full' }"
              @click="$emit('switch-type', 'full')"
            >
              01 全展开总图（13 子系统完整版）
            </button>
            <button
              type="button"
              class="td-tab"
              :class="{ 'is-active': diagramType === 'overview' }"
              @click="$emit('switch-type', 'overview')"
            >
              00 系统总览图
            </button>
          </div>

          <div class="td-modal__tools">
            <button type="button" class="td-tool" @click="zoom = Math.max(0.6, +(zoom - 0.25).toFixed(2))">−</button>
            <span class="td-zoom-val">{{ Math.round(zoom * 100) }}%</span>
            <button type="button" class="td-tool" @click="zoom = Math.min(2.8, +(zoom + 0.25).toFixed(2))">+</button>
            <button type="button" class="td-tool" @click="zoom = 1">100%</button>
            <button type="button" class="td-tool td-tool--close" @click="$emit('close')">关闭 ✕</button>
          </div>
        </header>

        <div class="td-modal__viewport">
          <img
            :src="currentSrc"
            :alt="diagramType === 'full' ? 'StreamFlex 毕业设计 01 全展开总图' : 'StreamFlex 毕业设计 00 系统总览图'"
            class="td-modal__img"
            :style="{ width: `${zoom * 100}%` }"
          />
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import fullBlueprintUrl from '@/assets/gallery/thesis-full-blueprint.png'
import overviewUrl from '@/assets/gallery/thesis-overview.png'

const props = defineProps({
  open: { type: Boolean, default: false },
  diagramType: { type: String, default: 'full' }
})

const emit = defineEmits(['close', 'switch-type'])
const zoom = ref(1)

watch(() => props.diagramType, () => {
  zoom.value = 1
})

watch(() => props.open, (isOpen) => {
  if (isOpen) {
    zoom.value = 1
  }
  if (typeof document !== 'undefined') {
    document.body.style.overflow = isOpen ? 'hidden' : ''
  }
})

const currentSrc = computed(() => (
  props.diagramType === 'overview' ? overviewUrl : fullBlueprintUrl
))

function onKeydown(e) {
  if (e.key === 'Escape' && props.open) {
    emit('close')
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  if (typeof document !== 'undefined') {
    document.body.style.overflow = ''
  }
})
</script>

<style scoped>
.td-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 950;
  background: rgba(6, 8, 11, 0.88);
  backdrop-filter: blur(10px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}

.td-modal {
  width: min(1440px, 96vw);
  height: min(90vh, 920px);
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: #101319;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: 0 28px 80px rgba(0, 0, 0, 0.72);
}

.td-modal__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 10px 16px;
  background: #161a22;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.td-modal__tabs,
.td-modal__tools {
  display: flex;
  align-items: center;
  gap: 8px;
}

.td-tab {
  height: 32px;
  padding: 0 12px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: #0e1117;
  color: rgba(244, 242, 238, 0.68);
  font-family: var(--font-mono);
  font-size: 11.5px;
  cursor: pointer;
}

.td-tab.is-active {
  border-color: rgba(74, 222, 128, 0.52);
  background: rgba(22, 52, 36, 0.6);
  color: #ffffff;
}

.td-tool {
  height: 30px;
  padding: 0 10px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: #0e1117;
  color: #f4f2ee;
  font-family: var(--font-mono);
  font-size: 11.5px;
  cursor: pointer;
}

.td-tool--close {
  border-color: rgba(248, 113, 113, 0.45);
  color: #fecaca;
}

.td-zoom-val {
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: #8cf5c0;
  min-width: 44px;
  text-align: center;
}

.td-modal__viewport {
  flex: 1;
  overflow: auto;
  background: #f8fafc;
  padding: 18px;
}

.td-modal__img {
  display: block;
  margin: 0 auto;
  height: auto;
  max-width: none;
  border-radius: 6px;
}
</style>
