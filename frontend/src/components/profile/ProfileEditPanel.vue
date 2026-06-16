<template>
  <section class="content-card profile-edit-card">
    <SectionHeader title="编辑资料" description="更新头像、昵称和联系方式，保存后会同步到个人入口。" />

    <form class="profile-form profile-form--standalone" @submit.prevent="submit">
      <div class="profile-form__avatar-card">
        <div class="profile-form__avatar-preview">
          <img v-if="form.avatarUrl" :src="form.avatarUrl" :alt="`${form.nickname || '用户'}头像预览`">
          <i v-else class="fa-regular fa-user"></i>
        </div>
        <div class="profile-form__avatar-content">
          <strong>头像</strong>
          <p>支持 JPG、PNG、WEBP，建议小于 2MB。保存后会同步到头像入口。</p>
          <div class="profile-form__avatar-actions">
            <button class="ghost-button" type="button" @click="chooseAvatar">
              选择头像
            </button>
            <button
              v-if="form.avatarUrl"
              class="ghost-button"
              type="button"
              @click="removeAvatar"
            >
              移除头像
            </button>
          </div>
          <input
            ref="fileInput"
            class="profile-form__file-input"
            type="file"
            accept="image/*"
            @change="handleAvatarChange"
          >
        </div>
      </div>

      <label class="profile-form__field">
        <span>昵称</span>
        <input
          v-model="form.nickname"
          type="text"
          minlength="2"
          maxlength="24"
          placeholder="请输入昵称"
        >
      </label>
      <label class="profile-form__field">
        <span>邮箱</span>
        <input :value="profile.user.email" type="email" readonly>
      </label>
      <label class="profile-form__field">
        <span>手机号</span>
        <input
          v-model="form.phone"
          type="tel"
          inputmode="numeric"
          placeholder="请输入 11 位手机号"
        >
      </label>

      <div class="profile-form__footer">
        <p
          v-if="localError || error"
          class="profile-form__message profile-form__message--error"
        >
          {{ localError || error }}
        </p>
        <button class="primary-button" type="submit" :disabled="saving">
          {{ saving ? '保存中...' : '保存资料' }}
        </button>
      </div>
    </form>
  </section>
</template>

<script setup>
import { reactive, ref, watch } from 'vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'

const MAX_AVATAR_SIZE = 2 * 1024 * 1024

const props = defineProps({
  profile: {
    type: Object,
    required: true
  },
  saving: {
    type: Boolean,
    default: false
  },
  error: {
    type: String,
    default: ''
  }
})

const emit = defineEmits(['save'])
const fileInput = ref(null)
const localError = ref('')
const form = reactive({
  nickname: '',
  phone: '',
  avatarUrl: ''
})

watch(
  () => props.profile.user,
  (user) => {
    form.nickname = user?.nickname || ''
    form.phone = user?.phone || ''
    form.avatarUrl = user?.avatarUrl || ''
    localError.value = ''
    resetFileInput()
  },
  { immediate: true }
)

function chooseAvatar() {
  fileInput.value?.click()
}

async function handleAvatarChange(event) {
  const [file] = event.target.files || []
  if (!file) {
    return
  }

  localError.value = ''

  if (!file.type.startsWith('image/')) {
    localError.value = '请选择图片文件'
    resetFileInput()
    return
  }

  if (file.size > MAX_AVATAR_SIZE) {
    localError.value = '头像图片请控制在 2MB 以内'
    resetFileInput()
    return
  }

  try {
    form.avatarUrl = await readFileAsDataUrl(file)
  } catch (error) {
    localError.value = '头像读取失败，请重新选择'
  } finally {
    resetFileInput()
  }
}

function removeAvatar() {
  form.avatarUrl = ''
  localError.value = ''
  resetFileInput()
}

function resetFileInput() {
  if (fileInput.value) {
    fileInput.value.value = ''
  }
}

function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(typeof reader.result === 'string' ? reader.result : '')
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })
}

function submit() {
  localError.value = ''

  const nickname = form.nickname.trim()
  const phone = form.phone.trim()

  if (!nickname) {
    localError.value = '请输入昵称'
    return
  }

  if (nickname.length < 2 || nickname.length > 24) {
    localError.value = '昵称长度需要在 2 到 24 个字符之间'
    return
  }

  if (phone && !/^1\d{10}$/.test(phone)) {
    localError.value = '请输入 11 位手机号'
    return
  }

  emit('save', {
    nickname,
    phone: phone || null,
    avatarUrl: form.avatarUrl || null
  })
}
</script>
