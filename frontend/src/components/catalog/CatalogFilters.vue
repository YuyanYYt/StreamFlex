<template>
  <div class="filter-pills index-filters" aria-label="影片筛选">
    <button type="button" class="filter-pill" :class="{ 'is-active': !active }" @click="$emit('reset')">全部</button>
    <label v-for="group in groups" :key="group.key" class="filter-select" :class="{ 'is-active': filters[group.key] }">
      <span>{{ filters[group.key] || group.label }} <i aria-hidden="true">⌄</i></span>
      <select :aria-label="group.label" :value="filters[group.key] || ''" @change="$emit('change', { [group.key]: $event.target.value })">
        <option value="">全部{{ group.label }}</option>
        <option v-for="option in group.options" :key="option" :value="option">{{ option }}</option>
      </select>
    </label>
  </div>
</template>
<script setup>
import { computed } from 'vue'
const props = defineProps({
  filters: {type:Object, required:true},
  genres: {type:Array,default:()=>[]}, years:{type:Array,default:()=>[]}, regions:{type:Array,default:()=>[]}
})
defineEmits(['change','reset'])
const groups = computed(() => [
  {key:'genre',label:'类型',options:props.genres},
  {key:'year',label:'年份',options:props.years},
  {key:'region',label:'地区',options:props.regions}
])
const active = computed(() => groups.value.some(group => props.filters[group.key]))
</script>
<style scoped>
.filter-select { display:flex; align-items:center; position:relative; height:34px; padding:0 16px; color:#d4d3ce; border:1px solid #ffffff30; border-radius:999px; font:11px var(--font-mono); background:#ffffff08; transition:border-color .18s ease, color .18s ease, background .18s ease; }
.filter-select:hover:not(.is-active) { color:#fff; border-color:#ffffff5c; background:#ffffff14; }
.filter-select i { font-style:normal; padding-left:4px; }
.filter-select.is-active { color:#111214; border-color:#f3f1ec; background:#f3f1ec; }
.filter-select select { position:absolute; inset:0; width:100%; opacity:0; cursor:pointer; }
.filter-select:focus-within { outline:2px solid #22c55e; outline-offset:2px; }
</style>
