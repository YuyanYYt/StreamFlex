<template>
  <div class="catalog-toolbar">
    <div>
      <p class="catalog-toolbar__result">共找到 <strong>{{ total }}</strong> 部内容</p>
    </div>
    <div class="catalog-toolbar__actions">
      <select :value="sort" class="toolbar-select" aria-label="排序方式" @change="$emit('change-sort', $event.target.value)">
        <option value="latest">最新上架</option>
        <option value="rating">评分最高</option>
        <option value="hottest">播放最多</option>
      </select>
      <div class="view-switch">
        <button
          type="button"
          class="view-switch__button" aria-label="海报网格" :aria-pressed="view === 'grid'"
          :class="{ 'view-switch__button--active': view === 'grid' }"
          @click="$emit('change-view', 'grid')"
        >
          <i class="fa-solid fa-border-all"></i>
        </button>
        <button
          type="button"
          class="view-switch__button" aria-label="条目列表" :aria-pressed="view === 'list'"
          :class="{ 'view-switch__button--active': view === 'list' }"
          @click="$emit('change-view', 'list')"
        >
          <i class="fa-solid fa-list-ul"></i>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
defineProps({
  total: {
    type: Number,
    default: 0
  },
  sort: {
    type: String,
    default: 'latest'
  },
  view: {
    type: String,
    default: 'grid'
  }
})

defineEmits(['change-sort', 'change-view'])
</script>

<style scoped>
.catalog-toolbar { flex-direction: row; align-items: center; justify-content: space-between; flex-wrap: wrap; padding: 0 0 12px; margin-bottom: 20px; border: 0; border-bottom: 1px solid #1e2022; background: transparent; border-radius: 0; box-shadow: none; }
.catalog-toolbar__result { font-size: 13px; color: #62605a; }
.catalog-toolbar__result strong { margin-inline: 3px; font-family: var(--font-mono, ui-monospace, monospace); font-size: 20px; color: #111214; }
.catalog-toolbar__actions { gap: 8px; }
.toolbar-select, .view-switch__button { height: 33px; padding: 0 8px; background: #faf9f6; color: #202121; border: 1px solid #c6c5bf; border-radius: 3px; font-size: 12px; }
.toolbar-select { min-width: auto; }
.view-switch { gap: 2px; }
.view-switch__button { width: 34px; }
.view-switch__button--active { color: #f3f1ec; background: #16171a; border-color: #16171a; box-shadow: none; }
</style>
