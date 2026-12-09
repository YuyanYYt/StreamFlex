<template>
  <AuthCard mode="login" :loading="authStore.loading" :error="authStore.error" @submit="submit" />
</template>

<script setup>
import { loginRedirect } from '@/utils/auth-session'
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
    const data = await authStore.login({
      email: payload.email,
      password: payload.password
    })
    if (!data) {
      return
    }

    const safeRedirect = loginRedirect(route.query.redirect)
    router.push(safeRedirect)
  } catch (error) {
    // The store already exposes a user-facing error message for the form.
  }
}
</script>
