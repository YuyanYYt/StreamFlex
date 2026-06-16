<template>
  <AuthCard mode="login" :loading="authStore.loading" :error="authStore.error" @submit="submit" />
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
    const data = await authStore.login({
      email: payload.email,
      password: payload.password
    })

    router.push(route.query.redirect?.toString() || (data.user?.admin ? '/Flex/admin' : '/Flex'))
  } catch (error) {
    // The store already exposes a user-facing error message for the form.
  }
}
</script>
