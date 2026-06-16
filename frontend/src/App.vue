<template>
  <AppShell v-if="layout === 'app'">
    <router-view />
  </AppShell>
  <AdminShell v-else-if="layout === 'admin'">
    <router-view />
  </AdminShell>
  <router-view v-else />
  <FloatingAiAssistant />
</template>

<script setup>
import { computed, watchEffect } from 'vue'
import { useRoute } from 'vue-router'
import FloatingAiAssistant from '@/components/assistant/FloatingAiAssistant.vue'
import AdminShell from '@/components/layout/AdminShell.vue'
import AppShell from '@/components/layout/AppShell.vue'

const route = useRoute()

const layout = computed(() => {
  if (route.meta.layout === 'admin') {
    return 'admin'
  }

  if (route.meta.layout === 'auth') {
    return 'auth'
  }

  return 'app'
})

watchEffect(() => {
  const suffix = route.meta.title ? ` - ${route.meta.title}` : ''
  document.title = `StreamFlex${suffix}`
})
</script>
