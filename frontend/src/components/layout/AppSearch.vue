<template>
  <form
    ref="rootRef"
    class="app-search"
    role="search"
    @submit.prevent="submitSearch(modelValue)"
    @keydown.esc="close"
  >
    <i class="fa-solid fa-magnifying-glass"></i>
    <input
      :value="modelValue"
      type="text"
      data-testid="app-search-input"
      autocomplete="off"
      aria-label="搜索电影或剧集"
      :placeholder="placeholder"
      @input="handleInput"
      @focus="open"
    >

    <div v-if="suggest && isOpen && hasContent" class="app-search__panel" data-testid="app-search-panel">
      <template v-if="suggestions.length">
        <p class="app-search__label">搜索联想</p>
        <button
          v-for="item in suggestions"
          :key="`${item.kind}-${item.mediaId || item.text}`"
          class="app-search__option"
          type="button"
          data-testid="app-search-suggestion"
          @click="pick(item)"
        >
          <i :class="item.kind === 'media' ? 'fa-solid fa-circle-play' : 'fa-solid fa-hashtag'"></i>
          <span class="app-search__option-text">{{ item.text }}</span>
          <small>{{ item.hint }}</small>
        </button>
      </template>

      <template v-if="!modelValue.trim() && history.length">
        <p class="app-search__label">
          最近搜索
          <button type="button" class="app-search__clear" @click="clearHistory">清空</button>
        </p>
        <div class="app-search__chips">
          <button
            v-for="keyword in history"
            :key="keyword"
            class="filter-chip"
            type="button"
            @click="submitSearch(keyword)"
          >
            {{ keyword }}
          </button>
        </div>
      </template>

      <template v-if="hotKeywords.length">
        <p class="app-search__label">热门搜索</p>
        <div class="app-search__chips">
          <button
            v-for="(keyword, index) in hotKeywords"
            :key="keyword"
            class="filter-chip"
            type="button"
            data-testid="app-search-hot"
            @click="submitSearch(keyword)"
          >
            <span class="app-search__rank" :class="{ 'app-search__rank--top': index < 3 }">{{ index + 1 }}</span>
            {{ keyword }}
          </button>
        </div>
      </template>
    </div>
  </form>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { fetchSearchSuggestions } from '@/api/search'

const HISTORY_STORAGE_KEY = 'streamflex-search-history'
const HISTORY_LIMIT = 8

const props = defineProps({
  modelValue: {
    type: String,
    default: ''
  },
  placeholder: {
    type: String,
    default: '搜索电影、剧集、榜单...'
  },
  suggest: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['update:modelValue', 'submit'])
const router = useRouter()
const rootRef = ref(null)
const isOpen = ref(false)
const suggestions = ref([])
const hotKeywords = ref([])
const history = ref(readHistory())
let debounceTimer
let requestSequence = 0

const hasContent = computed(() => (
  suggestions.value.length > 0 ||
  hotKeywords.value.length > 0 ||
  (!props.modelValue.trim() && history.value.length > 0)
))

onMounted(() => {
  document.addEventListener('pointerdown', handleOutsidePointer)
})

onBeforeUnmount(() => {
  requestSequence++
  document.removeEventListener('pointerdown', handleOutsidePointer)
  clearTimeout(debounceTimer)
})

function handleInput(event) {
  emit('update:modelValue', event.target.value)
  if (!props.suggest) {
    return
  }
  isOpen.value = true
  requestSequence++
  suggestions.value = []
  clearTimeout(debounceTimer)
  const query = event.target.value
  debounceTimer = setTimeout(() => loadSuggestions(query), 180)
}

function open() {
  if (!props.suggest) {
    return
  }
  isOpen.value = true
  loadSuggestions(props.modelValue)
}

function close() {
  isOpen.value = false
}

async function loadSuggestions(query) {
  const sequence = ++requestSequence
  try {
    const data = await fetchSearchSuggestions(query)
    // Ignore a slow response for text the user has already replaced.
    if (sequence !== requestSequence) {
      return
    }
    suggestions.value = data.suggestions ?? []
    hotKeywords.value = data.hotKeywords ?? []
  } catch (error) {
    if (sequence === requestSequence) {
      suggestions.value = []
    }
  }
}

function pick(item) {
  if (item.kind === 'media' && item.mediaId) {
    close()
    router.push({ name: 'watch', params: { id: item.mediaId } })
    return
  }
  submitSearch(item.text)
}

function submitSearch(value) {
  const keyword = (value || '').trim()
  if (keyword) {
    history.value = [keyword, ...history.value.filter((item) => item !== keyword)].slice(0, HISTORY_LIMIT)
    writeHistory(history.value)
  }
  emit('update:modelValue', keyword)
  emit('submit', keyword)
  close()
}

function clearHistory() {
  history.value = []
  writeHistory([])
}

function handleOutsidePointer(event) {
  if (rootRef.value && !rootRef.value.contains(event.target)) {
    close()
  }
}

function readHistory() {
  try {
    const stored = JSON.parse(localStorage.getItem(HISTORY_STORAGE_KEY) || '[]')
    return Array.isArray(stored) ? stored.filter((item) => typeof item === 'string').slice(0, HISTORY_LIMIT) : []
  } catch (error) {
    return []
  }
}

function writeHistory(items) {
  try {
    localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(items))
  } catch (error) {
    // Search works without a remembered history.
  }
}
</script>

<style scoped>
.app-search { width: 100%; }
.app-search > i { top: 21px; }
.app-search input { color: var(--ink); background: var(--paper); font-size: 14px; line-height: 20px; border-radius: 5px; padding: 10px 12px 10px 38px; }
.app-search input::placeholder { color: #64625d; }

.app-search__panel {
  position: relative;
  margin-top: 8px;
  z-index: 60;
  width: 100%;
  padding: 0.9rem;
  border: 1px solid rgba(255, 255, 255, 0.58);
  border-radius: 6px;
  background: var(--card-strong);
  box-shadow: var(--shadow-strong);
  color: var(--ink);
}

.app-search__label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 0.2rem 0.3rem 0.55rem;
  color: var(--text-soft);
  font-size: 0.82rem;
  font-weight: 700;
}

.app-search__label:not(:first-child) {
  margin-top: 0.9rem;
}

.app-search__clear {
  padding: 0;
  border: none;
  background: transparent;
  color: var(--primary-soft);
  font-size: 0.82rem;
  cursor: pointer;
}

.app-search__option {
  display: grid;
  grid-template-columns: 1.4rem minmax(0, 1fr) auto;
  align-items: center;
  gap: 0.55rem;
  width: 100%;
  padding: 0.6rem 0.7rem;
  border: none;
  border-radius: 14px;
  background: transparent;
  color: var(--text-main);
  text-align: left;
  cursor: pointer;
}

.app-search__option:hover,
.app-search__option:focus-visible {
  background: rgba(15, 23, 42, 0.06);
  outline: none;
}

.app-search__option i {
  position: static;
  transform: none;
  color: var(--primary-soft);
}

.app-search__option-text {
  overflow: hidden;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.app-search__option small {
  color: var(--text-soft);
}

.app-search__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.app-search__chips .filter-chip {
  gap: 0.4rem;
  padding: 0.4rem 0.7rem;
  font-size: 0.86rem;
}

.app-search__rank {
  color: var(--text-soft);
  font-weight: 800;
}

.app-search__rank--top {
  color: var(--vip-start);
}
</style>
