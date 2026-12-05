<template>
  <div class="film-notes">
    <section class="notes-sanctuary">
      <div class="sec-wrap notes-directory">
        <header class="notes-hero-head">
          <div class="notes-eyebrow">{{ label }}</div>
          <h1 class="notes-title">{{ title }}</h1>
          <p v-if="description" class="notes-subtitle">{{ description }}</p>
        </header>
        <div class="notes-dir-grid">
          <aside class="notes-sidebar"><slot name="sidebar" /></aside>
          <div class="directory-entries"><slot /></div>
        </div>
      </div>
    </section>
    <div class="section-boundary">
      <canvas class="boundary-canvas" data-from="#F3F1EC" data-to="#16171A"></canvas>
    </div>
  </div>
</template>

<script setup>
import './notes.css'

defineProps({
  label: { type: String, required: true },
  title: { type: String, required: true },
  description: { type: String, default: '' }
})
</script>

<style scoped>
.directory-entries { min-width: 0; }
.notes-title { margin-top: 0; }
.notes-subtitle { margin-bottom: 0; }
</style>
