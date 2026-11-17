<template>
  <section v-if="outline?.ready" class="content-card ai-outline" data-testid="ai-outline">
    <SectionHeader
      title="AI 看点"
      description="多模态大模型在入库时逐段理解画面与声音后生成，点击即可跳转到对应时间。"
    />

    <p class="ai-outline__summary">{{ outline.summary }}</p>

    <div v-if="outline.highlights.length" class="tag-row ai-outline__highlights">
      <button
        v-for="highlight in outline.highlights"
        :key="`${highlight.startSeconds}-${highlight.title}`"
        class="tag-chip tag-chip--light ai-outline__highlight"
        type="button"
        :title="highlight.reason"
        @click="$emit('seek', highlight.startSeconds)"
      >
        <i class="fa-solid fa-bolt"></i>
        {{ formatTimestamp(highlight.startSeconds) }} · {{ highlight.title }}
      </button>
    </div>

    <ol v-if="outline.chapters.length" class="ai-outline__chapters">
      <li v-for="(chapter, index) in outline.chapters" :key="`${chapter.startSeconds}-${index}`">
        <button
          class="ai-outline__chapter"
          type="button"
          :data-testid="`ai-chapter-${index}`"
          :class="{ 'ai-outline__chapter--active': index === activeIndex }"
          @click="$emit('seek', chapter.startSeconds)"
        >
          <span class="ai-outline__time">
            {{ formatTimestamp(chapter.startSeconds) }}
          </span>
          <span class="ai-outline__copy">
            <strong>{{ chapter.title }}</strong>
            <span>{{ chapter.summary }}</span>
          </span>
        </button>
      </li>
    </ol>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { formatTimestamp } from '@/utils/formatters'

const props = defineProps({
  outline: {
    type: Object,
    default: null
  },
  currentTime: {
    type: Number,
    default: 0
  }
})

defineEmits(['seek'])

const activeIndex = computed(() => {
  const chapters = props.outline?.chapters ?? []
  let active = -1
  chapters.forEach((chapter, index) => {
    if (props.currentTime >= chapter.startSeconds) {
      active = index
    }
  })
  return props.currentTime > 0 ? active : -1
})
</script>

<style scoped>
.ai-outline__summary {
  margin: 0;
  color: var(--text-subtle);
  line-height: 1.8;
}

.ai-outline__highlights {
  margin-top: 1rem;
}

.ai-outline__highlight {
  gap: 0.4rem;
  cursor: pointer;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}

.ai-outline__highlight:hover {
  transform: translateY(-1px);
  box-shadow: 0 10px 22px rgba(15, 23, 42, 0.08);
}

.ai-outline__chapters {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 0.75rem;
  margin: 1.2rem 0 0;
  padding: 0;
  list-style: none;
}

.ai-outline__chapter {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 0.85rem;
  width: 100%;
  height: 100%;
  padding: 0.9rem 1rem;
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.7);
  color: var(--text-main);
  text-align: left;
  cursor: pointer;
  transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
}

.ai-outline__chapter:hover {
  transform: translateY(-1px);
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.08);
}

.ai-outline__chapter--active {
  border-color: rgba(37, 99, 235, 0.28);
  box-shadow: 0 12px 28px rgba(37, 99, 235, 0.12);
}

.ai-outline__time {
  align-self: start;
  padding: 0.3rem 0.6rem;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.06);
  color: var(--primary-soft);
  font-size: 0.85rem;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.ai-outline__copy {
  display: grid;
  gap: 0.3rem;
  min-width: 0;
}

.ai-outline__copy span {
  color: var(--text-soft);
  font-size: 0.92rem;
  line-height: 1.6;
}
</style>
