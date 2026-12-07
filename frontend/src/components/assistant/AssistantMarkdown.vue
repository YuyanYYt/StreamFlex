<template>
  <div class="assistant-markdown" v-html="html" @click="seekToClip" @wheel="handleWheel" />
</template>

<script setup>
import { computed } from 'vue'
import { renderAssistantMarkdown } from '@/utils/assistantMarkdown'

const props = defineProps({
  content: {
    type: String,
    required: true
  },
  citations: {
    type: Array,
    default: () => []
  }
})
const emit = defineEmits(['seek'])

const html = computed(() => renderAssistantMarkdown(props.content, props.citations))

function seekToClip(event) {
  const id = event.target.closest?.('a[data-story-clip]')?.dataset.storyClip
  if (!id) return
  event.preventDefault()
  const clip = props.citations.find(item => item.id === id)
  if (clip) emit('seek', clip.startSeconds)
}

function handleWheel(event) {
  const scrollable = event.target.closest?.('pre, .assistant-markdown__table')
  if (scrollable?.scrollWidth > scrollable?.clientWidth &&
    (event.shiftKey || Math.abs(event.deltaX) > Math.abs(event.deltaY))) {
    event.stopPropagation()
  }
}
</script>

<style scoped>
.assistant-markdown {
  min-width: 0;
  overflow-wrap: anywhere;
  font-size: 0.95rem;
  line-height: 1.65;
}

.assistant-markdown :deep(:is(p, ul, ol, pre, blockquote, hr, .assistant-markdown__table)) {
  margin: 0.5rem 0;
}

.assistant-markdown :deep(:is(h1, h2, h3, h4, h5, h6)) {
  margin: 0.8rem 0 0.3rem;
  font-size: 0.95rem;
  font-weight: 750;
  line-height: 1.45;
}

.assistant-markdown :deep(:is(h1, h2)) {
  font-size: 1.05rem;
}

.assistant-markdown > :deep(:first-child) {
  margin-block-start: 0;
}

.assistant-markdown > :deep(:last-child) {
  margin-block-end: 0;
}

.assistant-markdown :deep(:is(ul, ol)) {
  padding-inline-start: 1.25rem;
}

.assistant-markdown :deep(li + li) {
  margin-top: 0.25rem;
}

.assistant-markdown :deep(blockquote) {
  padding-inline-start: 0.65rem;
  border-inline-start: 2px solid #a6afa0;
  color: var(--ai-muted);
}

.assistant-markdown :deep(a[href]) {
  color: #1f653c;
  text-underline-offset: 0.16em;
}

.assistant-markdown :deep(.assistant-markdown__clip) {
  display: inline-block;
  padding: 0.04em 0.42em;
  margin-inline: 0.06em;
  border: 1px solid rgba(22, 163, 74, 0.32);
  border-radius: 3px;
  background: rgba(34, 197, 94, 0.11);
  color: #14532d;
  font-weight: 650;
  text-decoration: none;
  transition: background 0.15s ease, border-color 0.15s ease;
}

.assistant-markdown :deep(.assistant-markdown__clip:hover) {
  border-color: rgba(22, 163, 74, 0.65);
  background: rgba(34, 197, 94, 0.2);
}

.assistant-markdown :deep(code) {
  padding: 0.08em 0.27em;
  border-radius: 0.25em;
  background: #e6e4dc;
  font-size: 0.86em;
}

.assistant-markdown :deep(:is(pre, .assistant-markdown__table)) {
  max-width: 100%;
  overflow-x: auto;
  border: 1px solid var(--ai-line);
  border-radius: 0.25rem;
}

.assistant-markdown :deep(pre) {
  padding: 0.55rem 0.65rem;
  background: #ebe9e1;
  white-space: pre;
}

.assistant-markdown :deep(pre code) {
  padding: 0;
  background: transparent;
  overflow-wrap: normal;
}

.assistant-markdown :deep(table) {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.86rem;
}

.assistant-markdown :deep(:is(th, td)) {
  min-width: 6ch;
  padding: 0.32rem 0.48rem;
  border-bottom: 1px solid var(--ai-line);
  text-align: start;
}

.assistant-markdown :deep(th) {
  background: #ebe9e1;
}

.assistant-markdown :deep(tbody tr:last-child td) {
  border-bottom: 0;
}

.assistant-markdown :deep(hr) {
  border: 0;
  border-top: 1px solid var(--ai-line);
}
</style>
