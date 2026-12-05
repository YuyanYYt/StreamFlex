<template><canvas ref="canvas" aria-hidden="true"></canvas></template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { mountExperiment } from '@/components/lab/experimentRenderers'

const props = defineProps({ id: { type: String, required: true }, params: { type: Array, required: true }, paused: Boolean })
const canvas = ref(null)
let scene
onMounted(() => { scene = mountExperiment(canvas.value, props.id, () => props.params, () => props.paused) })
watch(() => [props.paused, ...props.params], () => scene?.redraw())
onBeforeUnmount(() => scene?.dispose())
</script>
