<template>
  <div class="catalog-toolbar">
    <div>
      <p class="catalog-toolbar__result">共找到 <strong>{{ total }}</strong> 部内容</p>
    </div>
    <div class="catalog-toolbar__actions">
      <select :value="sort" class="toolbar-select" @change="$emit('change-sort', $event.target.value)">
        <option value="latest">最新上架</option>
        <option value="rating">评分最高</option>
        <option value="hottest">播放最多</option>
      </select>
      <div class="view-switch">
        <button
          type="button"
          class="view-switch__button"
          :class="{ 'view-switch__button--active': view === 'grid' }"
          @click="$emit('change-view', 'grid')"
        >
          <i class="fa-solid fa-border-all"></i>
        </button>
        <button
          type="button"
          class="view-switch__button"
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
