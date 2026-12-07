<template>
  <header class="archive-heading" :class="{ 'archive-heading--dark': dark || media, 'archive-heading--feature': media }">
    <div class="archive-heading__copy">
      <span v-if="badge" class="archive-heading__label">{{ badge }}</span>
      <h1>{{ title }}</h1>
      <p v-if="description">{{ description }}</p>
      <div v-if="$slots.actions" class="archive-heading__actions"><slot name="actions" /></div>
    </div>
    <div v-if="media" class="archive-heading__frame">
      <img :src="archivePoster(media)" :alt="media.title" loading="lazy" decoding="async">
    </div>
    <div v-else-if="dark" class="archive-heading__optics" aria-hidden="true"><i></i></div>
  </header>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
defineProps({
  title: { type: String, required: true },
  description: { type: String, default: '' },
  badge: { type: String, default: '' },
  media: { type: Object, default: null },
  dark: Boolean
})
</script>

<style scoped>
.archive-heading {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  padding: clamp(24px, 4vw, 64px) 0 clamp(24px, 3vw, 46px);
  border-bottom: 1px solid var(--line, #ceccc4);
  color: var(--ink, #111214);
}
.archive-heading--dark {
  padding: clamp(28px, 4.5vw, 70px);
  color: #f3f1ec;
  background: var(--dark-room, #16171a);
  border: 0;
}
.archive-heading__copy { position: relative; z-index: 1; max-width: 55rem; }
.archive-heading__label {
  display: inline-flex; align-items: center; gap: 10px;
  margin-bottom: 16px; font: 600 11px/1.3 var(--font-mono, ui-monospace, monospace);
  letter-spacing: .11em; text-transform: uppercase;
}
.archive-heading__label::before { content: ''; width: 6px; height: 6px; border-radius: 50%; background: #16a34a; }
.archive-heading--dark .archive-heading__label::before { background: #22c55e; box-shadow: 0 0 8px #22c55e70; }
.archive-heading h1 {
  margin: 0; max-width: 20ch; font: 700 clamp(36px, 5.2vw, 78px)/1.12 var(--font-display, 'PingFang SC', sans-serif);
  letter-spacing: -.052em; text-wrap: balance; overflow-wrap: anywhere;
}
.archive-heading p {
  max-width: 48ch; margin: 16px 0 0; font-size: clamp(14px,1.3vw,17px); line-height: 1.78;
  color: color-mix(in srgb, currentColor 73%, transparent);
}
.archive-heading__actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 24px; }
.archive-heading--dark .archive-heading__actions :deep(.primary-button) { color: #151618; background: #f3f1ec; }
.archive-heading--feature { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(200px, .9fr); align-items: center; gap: clamp(18px,4vw,64px); }
.archive-heading__frame { position: relative; padding: 10px 0; border-block: 1px dashed #9e9d96; }
.archive-heading__frame img { width: 100%; aspect-ratio: 2.15; object-fit: cover; }
.archive-heading__optics {
  position: absolute; z-index: -1; inset: 0 0 0 54%; overflow: hidden;
  background: radial-gradient(circle, #f3f1ec27 .7px, transparent 1px) 0 0/6px 6px;
  mask-image: linear-gradient(90deg,transparent,#000 30%);
}
.archive-heading__optics i, .archive-heading__optics i::before {
  position: absolute; left: 10%; top: -25%; width: 80%; height: 155%;
  content: ''; border-radius: 50%; transform: rotate(-25deg);
  background: repeating-radial-gradient(ellipse at center, transparent 0 5px, #eceae475 5.5px 6px, transparent 6.5px 10px);
}
.archive-heading__optics i::before { left: 20%; top: 0; width: 96%; height: 100%; transform: rotate(18deg); }
@media (max-width: 640px) {
  .archive-heading--feature { grid-template-columns: 1fr; }
  .archive-heading__frame img { aspect-ratio: 2.6; }
  .archive-heading__optics { left: 65%; opacity: .55; }
}
</style>
