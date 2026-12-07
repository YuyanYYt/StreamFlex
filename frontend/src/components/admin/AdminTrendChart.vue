<template>
  <div class="admin-trend-chart">
    <div class="admin-trend-chart__head">
      <div>
        <h3 v-if="title">{{ title }}</h3>
        <p v-if="description">{{ description }}</p>
      </div>
      <div class="admin-trend-chart__legend">
        <span><i class="admin-trend-chart__dot admin-trend-chart__dot--views"></i>播放</span>
        <span><i class="admin-trend-chart__dot admin-trend-chart__dot--completions"></i>完播</span>
        <span><i class="admin-trend-chart__dot admin-trend-chart__dot--unique"></i>UV</span>
      </div>
    </div>

    <div v-if="normalizedPoints.length" class="admin-trend-chart__body">
      <div
        v-for="point in normalizedPoints"
        :key="point.date"
        class="admin-trend-chart__column"
      >
        <div class="admin-trend-chart__bars">
          <span
            class="admin-trend-chart__bar admin-trend-chart__bar--views"
            :style="{ height: `${point.viewsHeight}%` }"
            :title="`${point.date} 播放 ${point.views}`"
          ></span>
          <span
            class="admin-trend-chart__bar admin-trend-chart__bar--completions"
            :style="{ height: `${point.completionsHeight}%` }"
            :title="`${point.date} 完播 ${point.completions}`"
          ></span>
          <span
            class="admin-trend-chart__bar admin-trend-chart__bar--unique"
            :style="{ height: `${point.uniqueHeight}%` }"
            :title="`${point.date} 独立观众 ${point.uniqueViewers}`"
          ></span>
        </div>
        <strong>{{ point.views }}</strong>
        <small>{{ point.uniqueViewers }} UV</small>
        <span>{{ formatDate(point.date) }}</span>
      </div>
    </div>

    <div v-else class="empty-state empty-state--compact">
      <h3>暂无趋势数据</h3>
      <p>开始播放后，这里会逐步出现按天聚合的数据。</p>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  points: {
    type: Array,
    default: () => []
  },
  title: {
    type: String,
    default: ''
  },
  description: {
    type: String,
    default: ''
  }
})

const normalizedPoints = computed(() => {
  const maximum = Math.max(1, ...props.points.map((point) =>
    Math.max(point.views || 0, point.completions || 0, point.uniqueViewers || 0)
  ))
  const height = (count) => (Math.max(0, count || 0) / maximum) * 100

  return props.points.map((point) => ({
    ...point,
    viewsHeight: height(point.views),
    completionsHeight: height(point.completions),
    uniqueHeight: height(point.uniqueViewers)
  }))
})

function formatDate(value) {
  if (!value) {
    return '--'
  }

  const [, month, day] = value.split('-')
  return `${month}/${day}`
}
</script>

<style scoped>
.admin-trend-chart {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.admin-trend-chart__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
}

.admin-trend-chart__head h3 {
  margin: 0;
}

.admin-trend-chart__head p {
  margin: 0.35rem 0 0;
  color: var(--text-soft);
}

.admin-trend-chart__legend {
  display: flex;
  flex-wrap: wrap;
  gap: 0.85rem;
  color: var(--text-soft);
  font-size: 0.88rem;
}

.admin-trend-chart__legend span {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
}

.admin-trend-chart__dot {
  display: inline-block;
  width: .6rem;
  height: .6rem;
}
.admin-trend-chart__dot--views,
.admin-trend-chart__bar--views { background: var(--trend-green, #196e41); }
.admin-trend-chart__dot--completions,
.admin-trend-chart__bar--completions { background: var(--trend-neutral, #555751); }
.admin-trend-chart__dot--unique,
.admin-trend-chart__bar--unique {
  background: rgba(197, 196, 191, 0.45);
  border: 1px solid var(--trend-neutral, #7c7b74);
}
.admin-trend-chart .empty-state {
  border-color: var(--trend-line, var(--studio-line));
  color: var(--text-soft);
}
.admin-trend-chart .empty-state h3 {
  color: inherit;
}
.admin-trend-chart__body {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(3.1rem, 1fr);
  align-items: end;
  overflow-x: auto;
  padding-bottom: .45rem;
  font: .73rem/1.25 var(--studio-mono);
  font-variant-numeric: tabular-nums;
  scrollbar-color: var(--trend-neutral, #b7b5ac) transparent;
}
.admin-trend-chart__column {
  display: grid;
  gap: .28rem;
  min-width: 0;
  text-align: center;
}
.admin-trend-chart__bars {
  display: flex;
  justify-content: center;
  align-items: end;
  gap: 2px;
  height: 136px;
  margin-bottom: .4rem;
  border-bottom: 1px solid var(--trend-line, #cbc9c2);
  background: repeating-linear-gradient(to top, transparent 0 31px, var(--trend-line, #dedbd3) 31px 32px);
}
.admin-trend-chart__bar { display: block; width: min(20%, 15px); }
.admin-trend-chart__column strong { font-size: .92rem; }
.admin-trend-chart__column small,
.admin-trend-chart__column > span { color: var(--text-soft); font-size: .7rem; }
</style>
