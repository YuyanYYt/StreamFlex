<template>
  <div class="app-shell">
    <a class="skip-to-content" href="#film-main">跳至主要内容</a>
    <AppHeader />
    <main ref="main" id="film-main" tabindex="-1" class="folio-main"><slot /></main>
    <GalleryFooter />
    <ToastViewport />
  </div>
</template>
<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import AppHeader from './AppHeader.vue'
import ToastViewport from '@/components/shared/ToastViewport.vue'
import GalleryFooter from '@/components/gallery/GalleryFooter.vue'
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
.skip-to-content { position: fixed; z-index: 500; top: -100px; left: 12px; background: var(--paper); color: var(--ink); padding: 10px 16px; }
.skip-to-content:focus { top: 8px; }
</style>
