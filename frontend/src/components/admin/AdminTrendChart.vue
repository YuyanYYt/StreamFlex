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
  const maxViews = Math.max(1, ...props.points.map((point) => point.views || 0))
  const maxCompletions = Math.max(1, ...props.points.map((point) => point.completions || 0))

  return props.points.map((point) => ({
    ...point,
    viewsHeight: Math.max(10, Math.round(((point.views || 0) / maxViews) * 100)),
    completionsHeight: Math.max(8, Math.round(((point.completions || 0) / maxCompletions) * 100))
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
  width: 0.7rem;
  height: 0.7rem;
  border-radius: 999px;
  display: inline-block;
}

.admin-trend-chart__dot--views,
.admin-trend-chart__bar--views {
  background: linear-gradient(180deg, #0ea5e9, #2563eb);
}

.admin-trend-chart__dot--completions,
.admin-trend-chart__bar--completions {
  background: linear-gradient(180deg, #22c55e, #0f766e);
}

.admin-trend-chart__dot--unique {
  background: #64748b;
}

.admin-trend-chart__body {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(54px, 1fr));
  gap: 0.85rem;
  align-items: end;
}

.admin-trend-chart__column {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.35rem;
  min-width: 0;
}

.admin-trend-chart__bars {
  width: 100%;
  min-height: 148px;
  display: flex;
  align-items: end;
  justify-content: center;
  gap: 0.35rem;
  padding: 0.6rem 0.25rem 0.35rem;
  border-radius: 18px;
  background: rgba(248, 250, 252, 0.92);
}

.admin-trend-chart__bar {
  width: 0.85rem;
  border-radius: 999px 999px 0 0;
  min-height: 8px;
}

.admin-trend-chart__column strong {
  font-size: 0.92rem;
}

.admin-trend-chart__column small,
.admin-trend-chart__column span {
  color: var(--text-soft);
  font-size: 0.8rem;
}
</style>
