<template>
  <aside class="catalog-filters">
    <div class="catalog-filters__group">
      <span class="catalog-filters__label">类型</span>
      <div class="chip-row">
        <button
          v-for="item in genreOptions"
          :key="item"
          type="button"
          class="filter-chip"
          :class="{ 'filter-chip--active': filters.genre === item }"
          @click="$emit('change', { genre: filters.genre === item ? '' : item })"
        >
          {{ item }}
        </button>
      </div>
    </div>

    <div class="catalog-filters__group">
      <span class="catalog-filters__label">年份</span>
      <div class="chip-row">
        <button
          v-for="item in yearOptions"
          :key="item"
          type="button"
          class="filter-chip"
          :class="{ 'filter-chip--active': String(filters.year) === String(item) }"
          @click="$emit('change', { year: String(filters.year) === String(item) ? '' : item })"
        >
          {{ item }}
        </button>
      </div>
    </div>

    <div class="catalog-filters__group">
      <span class="catalog-filters__label">地区</span>
      <div class="chip-row">
        <button
          v-for="item in regionOptions"
          :key="item"
          type="button"
          class="filter-chip"
          :class="{ 'filter-chip--active': filters.region === item }"
          @click="$emit('change', { region: filters.region === item ? '' : item })"
        >
          {{ item }}
        </button>
      </div>
    </div>

    <button class="primary-button primary-button--wide" type="button" @click="$emit('reset')">
      清空筛选
    </button>
  </aside>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  filters: {
    type: Object,
    required: true
  },
  genres: {
    type: Array,
    default: () => []
  },
  years: {
    type: Array,
    default: () => []
  },
  regions: {
    type: Array,
    default: () => []
  }
})

defineEmits(['change', 'reset'])

const genreOptions = computed(() => props.genres)
const yearOptions = computed(() => props.years)
const regionOptions = computed(() => props.regions)
</script>
