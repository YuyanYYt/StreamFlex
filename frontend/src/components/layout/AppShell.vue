<template>
  <div class="app-shell">
    <div class="app-shell__glow app-shell__glow--one"></div>
    <div class="app-shell__glow app-shell__glow--two"></div>
    <div class="app-shell__glow app-shell__glow--three"></div>
    <AppHeader />
    <main class="app-shell__main">
      <slot />
    </main>
    <ToastViewport />
  </div>
</template>

<script setup>
import AppHeader from '@/components/layout/AppHeader.vue'
import ToastViewport from '@/components/shared/ToastViewport.vue'
</script>
