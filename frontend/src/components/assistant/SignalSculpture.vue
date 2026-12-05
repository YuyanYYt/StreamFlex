<template>
  <span aria-hidden="true" class="vortex-field" :class="{ 'vortex-field--compact': compact }">
    <canvas ref="canvas"></canvas>
  </span>
</template>
<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { mountAssistantVortex, vortexDefaults } from './karmanVortex'

const props = defineProps({
  compact: Boolean,
  busy: Boolean,
  params: { type: Array, default: vortexDefaults }
})
const canvas = ref(null)
let simulation
onMounted(() => { simulation = mountAssistantVortex(canvas.value, props) })
watch(() => [props.busy, ...props.params], () => simulation?.redraw())
onBeforeUnmount(() => simulation?.dispose())
</script>
<style scoped>
.vortex-field { display:block; width:100%; height:100%; overflow:hidden; }
.vortex-field canvas { display:block; width:100%; height:100%; }
.vortex-field--compact canvas { width:160px; height:122px; transform:scale(.285); transform-origin:top left; }
</style>
