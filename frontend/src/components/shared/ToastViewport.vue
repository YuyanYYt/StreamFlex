<template>
  <Teleport to="body">
    <div class="toast-viewport" aria-live="polite" aria-atomic="true">
      <article
        v-for="toast in toastStore.items"
        :key="toast.id"
        class="toast-card"
        :class="`toast-card--${toast.type}`"
      >
        <div class="toast-card__icon" aria-hidden="true">
          <i :class="toast.type === 'error' ? 'fa-solid fa-circle-exclamation' : 'fa-solid fa-circle-check'"></i>
        </div>
        <div class="toast-card__body">
          <strong>{{ toast.title }}</strong>
          <p>{{ toast.message }}</p>
        </div>
        <button class="toast-card__close" type="button" aria-label="关闭通知" @click="toastStore.remove(toast.id)">
          <i class="fa-solid fa-xmark" aria-hidden="true"></i>
        </button>
      </article>
    </div>
  </Teleport>
</template>

<script setup>
import { useToastStore } from '@/stores/toast'

const toastStore = useToastStore()
</script>
