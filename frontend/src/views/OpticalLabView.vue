<template>
  <div ref="lab" class="optical-lab" v-html="laboratory"></div>
</template>
<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import laboratory from '@/components/lab/laboratory.html?raw'
import '@/components/lab/laboratory.css'
import { mountSandbox } from '@/components/lab/sandbox'
import { mount as mountPixels } from '@/components/lab/lab-pixel-wave'
import { effectScope } from '@/components/gallery/effectScope'
import { language, localizeGallery } from '@/components/gallery/language'

const lab = ref(null)
const scope = effectScope()
onMounted(async () => {
  localizeGallery(lab.value)
  mountSandbox(scope)
  mountPixels(scope)
  const { mount } = await import('@/components/lab/lab-terminal-3d')
  if (!scope.signal.aborted) mount(scope)
})
watch(language, () => { if (lab.value) localizeGallery(lab.value) })
onBeforeUnmount(scope.dispose)
</script>
<style>
.optical-lab { background: var(--dark-room); color: var(--paper); }
.optical-lab :where(p,h1,h2,h3,ul) { margin: 0; padding: 0; }
.optical-lab .is-static-crt .lab-3d-host { background: #101112 url('@/assets/gallery/optical-terminal.png') center / cover no-repeat; }
.optical-lab .is-static-crt :is(.crt-dock,.crt-key-tip,.lab-hero-hint) { display: none; }
</style>
