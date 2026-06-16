<template>
  <form class="app-search" @submit.prevent="submitSearch">
    <i class="fa-solid fa-magnifying-glass"></i>
    <input
      :value="modelValue"
      type="text"
      :placeholder="placeholder"
      @input="$emit('update:modelValue', $event.target.value)"
    >
  </form>
</template>

<script setup>
const props = defineProps({
  modelValue: {
    type: String,
    default: ''
  },
  placeholder: {
    type: String,
    default: '搜索电影、剧集、榜单...'
  }
})

const emit = defineEmits(['update:modelValue', 'submit'])

function submitSearch() {
  emit('submit', props.modelValue)
}
</script>
