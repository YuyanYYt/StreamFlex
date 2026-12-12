<template>
  <form
    ref="rootRef"
    class="app-search"
    :class="{ 'app-search--dark': variant === 'dark' }"
    role="search"
    @submit.prevent="submitSearch(modelValue)"
    @keydown.esc="close"
  >
    <div class="app-search__field">
      <i class="fa-solid fa-magnifying-glass" aria-hidden="true"></i>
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
      <button
        v-if="modelValue"
        type="button"
        class="app-search__reset"
        aria-label="清空输入"
        @click="emit('update:modelValue', '')"
      >
        <i class="fa-solid fa-xmark" aria-hidden="true"></i>
      </button>
    </div>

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

      <template v-if="popularTitles.length">
        <p class="app-search__label">热门影片</p>
        <div class="app-search__chips">
          <button
            v-for="(title, index) in popularTitles"
            :key="title"
            class="filter-chip"
            type="button"
            data-testid="app-search-hot"
            @click="submitSearch(title)"
          >
            <span class="app-search__rank" :class="{ 'app-search__rank--top': index < 3 }">{{ index + 1 }}</span>
            {{ title }}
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
  },
  variant: {
    type: String,
    default: 'light'
  }
})

const emit = defineEmits(['update:modelValue', 'submit'])
const router = useRouter()
const rootRef = ref(null)
const isOpen = ref(false)
const suggestions = ref([])
const popularTitles = ref([])
const history = ref(readHistory())
let debounceTimer
let requestSequence = 0

const hasContent = computed(() => (
  suggestions.value.length > 0 ||
  popularTitles.value.length > 0 ||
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
  popularTitles.value = []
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
    popularTitles.value = data.hotKeywords ?? []
  } catch (error) {
    if (sequence === requestSequence) {
      suggestions.value = []
      popularTitles.value = []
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
.app-search {
  width: 100%;
}

.app-search__field {
  position: relative;
  display: flex;
  align-items: center;
}

.app-search__field > i {
  position: absolute;
  top: 50%;
  left: 13px;
  transform: translateY(-50%);
  color: var(--muted);
  font-size: 13px;
  pointer-events: none;
}

.app-search__field input {
  width: 100%;
  color: var(--ink);
  background: var(--paper-elevated);
  border: 1px solid var(--line-strong);
  font-size: 14px;
  line-height: 20px;
  border-radius: 6px;
  padding: 10px 34px 10px 38px;
  transition: border-color 0.18s ease, box-shadow 0.18s ease, background 0.18s ease;
}

.app-search__field input::placeholder {
  color: var(--muted);
}

.app-search__reset {
  position: absolute;
  right: 8px;
  top: 50%;
  transform: translateY(-50%);
  width: 24px;
  height: 24px;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}

.app-search__reset i {
  position: static;
  transform: none;
  font-size: 11px;
}

.app-search__reset:hover {
  color: var(--ink);
}

.app-search__panel {
  position: relative;
  margin-top: 8px;
  z-index: 60;
  width: 100%;
  max-height: min(320px, 44dvh);
  overflow-y: auto;
  padding: 0.85rem;
  border: 1px solid var(--line-strong);
  border-radius: 6px;
  background: var(--paper-elevated);
  box-shadow: var(--shadow-strong);
  color: var(--ink);
  scrollbar-width: thin;
}

.app-search__label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 0.1rem 0.25rem 0.55rem;
  color: var(--muted);
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.app-search__label:not(:first-child) {
  margin-top: 0.85rem;
  padding-top: 0.75rem;
  border-top: 1px solid var(--line);
}

.app-search__clear {
  padding: 0;
  border: none;
  background: transparent;
  color: var(--green-deep);
  font-family: var(--font-mono);
  font-size: 0.72rem;
  cursor: pointer;
}

.app-search__option {
  display: grid;
  grid-template-columns: 1.35rem minmax(0, 1fr) auto;
  align-items: center;
  gap: 0.55rem;
  width: 100%;
  padding: 0.55rem 0.6rem;
  border: none;
  border-radius: 5px;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
  transition: background 0.15s ease;
}

.app-search__option:hover,
.app-search__option:focus-visible {
  background: rgba(17, 18, 20, 0.06);
  outline: none;
}

.app-search__option i {
  position: static;
  transform: none;
  color: var(--green-deep);
  font-size: 12px;
}

.app-search__option-text {
  overflow: hidden;
  font-size: 0.88rem;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.app-search__option small {
  color: var(--muted);
  font-family: var(--font-mono);
  font-size: 0.72rem;
}

.app-search__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.app-search__chips .filter-chip {
  gap: 0.38rem;
  padding: 0.34rem 0.68rem;
  font-size: 0.8rem;
}

.app-search__rank {
  color: var(--muted);
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 700;
}

.app-search__rank--top {
  color: var(--green-deep);
}

/* Darkroom variant inside Global Command Directory */
.app-search--dark .app-search__field > i {
  color: rgba(244, 242, 238, 0.48);
}

.app-search--dark .app-search__field input {
  color: #f4f2ee;
  background: rgba(255, 255, 255, 0.05);
  border-color: rgba(255, 255, 255, 0.18);
}

.app-search--dark .app-search__field input::placeholder {
  color: rgba(244, 242, 238, 0.44);
}

.app-search--dark .app-search__field input:focus {
  border-color: var(--green);
  background: rgba(255, 255, 255, 0.08);
  box-shadow: 0 0 0 2px rgba(34, 197, 94, 0.2);
}

.app-search--dark .app-search__reset {
  color: rgba(244, 242, 238, 0.54);
}

.app-search--dark .app-search__reset:hover {
  color: #ffffff;
}

.app-search--dark .app-search__panel {
  border-color: rgba(255, 255, 255, 0.16);
  background: #1a1c20;
  color: #f4f2ee;
  box-shadow: 0 18px 40px rgba(0, 0, 0, 0.42);
}

.app-search--dark .app-search__label {
  color: rgba(244, 242, 238, 0.5);
  border-color: rgba(255, 255, 255, 0.1);
}

.app-search--dark .app-search__clear,
.app-search--dark .app-search__option i,
.app-search--dark .app-search__rank--top {
  color: var(--green);
}

.app-search--dark .app-search__option:hover,
.app-search--dark .app-search__option:focus-visible {
  background: rgba(255, 255, 255, 0.07);
}

.app-search--dark .app-search__option small,
.app-search--dark .app-search__rank {
  color: rgba(244, 242, 238, 0.5);
}

.app-search--dark .app-search__chips .filter-chip {
  color: rgba(244, 242, 238, 0.84);
  border-color: rgba(255, 255, 255, 0.16);
  background: rgba(255, 255, 255, 0.04);
}

.app-search--dark .app-search__chips .filter-chip:hover {
  color: #ffffff;
  border-color: rgba(34, 197, 94, 0.45);
  background: rgba(34, 197, 94, 0.12);
}
</style>
