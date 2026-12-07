<template>
  <div class="app-shell">
    <a class="skip-to-content" href="#film-main">跳至主要内容</a>
    <CinemaQuickDock />
    <CinemaCursor />
    <AppHeader />
    <main ref="main" id="film-main" tabindex="-1" class="folio-main"><slot /></main>
    <GalleryFooter />
  </div>
</template>
<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import AppHeader from './AppHeader.vue'
import GalleryFooter from '@/components/gallery/GalleryFooter.vue'
import CinemaCursor from '@/components/motion/CinemaCursor.vue'
import CinemaQuickDock from '@/components/motion/CinemaQuickDock.vue'
import { observeBoundaries } from '@/components/gallery/boundaries'
import '@/components/gallery/core.css'
const main = ref(null)
let dispose
onMounted(() => { dispose = observeBoundaries(main.value) })
onBeforeUnmount(() => dispose?.())
</script>
<style scoped>
.app-shell { overflow: clip; background: var(--paper); }
.folio-main { width: 100%; min-height: 72vh; }
.skip-to-content { position: fixed; z-index: 700; top: -100px; left: 12px; border-radius: 4px; border: 1px solid var(--line-strong); background: var(--paper-elevated); color: var(--ink); font-family: var(--font-mono); font-size: 12px; padding: 10px 16px; }
.skip-to-content:focus { top: 8px; }
</style>
