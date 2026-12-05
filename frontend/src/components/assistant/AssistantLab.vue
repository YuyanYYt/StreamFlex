<template>
  <section class="ai-lab" aria-label="卡门涡街字符实验">
    <div class="exp-hud-top">
      <span class="exp-tag">EXP-01 // SHADERS</span>
      <span class="exp-live-badge">{{ busy ? 'PROCESSING' : 'INTERACTIVE' }}</span>
    </div>
    <div class="exp-stage">
      <SignalSculpture :params="params" :busy="busy" />
      <span class="exp-stage-hint">移动指针扰动字符流</span>
    </div>
    <div class="ai-lab__footer">
      <strong>Karman Vortex Glyph Field</strong>
      <button class="modal-btn" type="button" :aria-expanded="tuning" @click="tuning = !tuning">
        {{ tuning ? '收起参数' : '调节参数 ↗' }}
      </button>
    </div>
    <div v-if="tuning" class="modal-controls">
      <label v-for="(label, i) in labels" :key="label" class="slider-group">
        <span class="slider-label-row"><span>{{ label }}</span><span class="slider-val">{{ params[i].toFixed(2) }}</span></span>
        <input v-model.number="params[i]" type="range" min="0" max="1" step=".01">
      </label>
      <div class="modal-actions"><button class="modal-btn" type="button" @click="params = [...defaults]">恢复默认</button></div>
    </div>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import { vortexDefaults } from './karmanVortex'
import SignalSculpture from './SignalSculpture.vue'

defineProps({ busy: Boolean })
const defaults = vortexDefaults()
const labels = ['Intensity / Speed', 'Scale / Density', 'Damping / Twist']
const params = ref([...defaults])
const tuning = ref(false)
</script>

<style scoped src="./assistant-lab.css"></style>
