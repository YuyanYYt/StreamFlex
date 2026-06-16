<template>
  <AuthCard mode="register" :loading="authStore.loading" :error="authStore.error" @submit="submit" />
</template>

<script setup>
import { onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AuthCard from '@/components/auth/AuthCard.vue'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

onMounted(() => {
  authStore.clearError()
})

async function submit(payload) {
  try {
    await authStore.register(payload)
    router.push(route.query.redirect?.toString() || '/Flex')
  } catch (error) {
    // The store already exposes a user-facing error message for the form.
  }
}
</script>
