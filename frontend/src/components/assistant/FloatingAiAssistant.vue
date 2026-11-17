<template>
  <Teleport to="body">
    <div class="floating-ai">
      <transition name="floating-ai-panel">
        <section
          v-if="isOpen"
          ref="panelRef"
          class="floating-ai__panel"
          :style="panelStyle"
          @wheel="handlePanelWheel"
        >
          <header class="floating-ai__panel-header">
            <div>
              <p class="floating-ai__eyebrow">{{ currentMediaId ? '影片解析' : 'StreamFlex 助手' }}</p>
              <h2>{{ currentMediaId ? '剧情 AI' : '帮你找片' }}</h2>
            </div>
            <button
              class="floating-ai__close"
              type="button"
              aria-label="收起聊天助手"
              @click="closePanel"
            >
              <i class="fa-solid fa-xmark"></i>
            </button>
          </header>

          <div ref="scrollBodyRef" class="floating-ai__body">
            <div class="floating-ai__context">
              <i :class="currentMediaId ? 'fa-solid fa-clapperboard' : 'fa-solid fa-compass'"></i>
              <span>{{ contextLabel }}</span>
            </div>

            <div
              v-if="outline"
              class="floating-ai__prompts floating-ai__tabs"
              role="tablist"
              aria-label="剧情 AI 视图"
            >
              <button
                class="floating-ai__prompt"
                type="button"
                role="tab"
                data-testid="story-ai-tab-outline"
                :aria-selected="activeTab === 'outline'"
                :class="{ 'floating-ai__prompt--active': activeTab === 'outline' }"
                @click="switchTab('outline')"
              >
                <i class="fa-solid fa-list-ul"></i>
                看点
              </button>
              <button
                class="floating-ai__prompt"
                type="button"
                role="tab"
                data-testid="story-ai-tab-chat"
                :aria-selected="activeTab === 'chat'"
                :class="{ 'floating-ai__prompt--active': activeTab === 'chat' }"
                @click="switchTab('chat')"
              >
                <i class="fa-regular fa-comments"></i>
                对话
              </button>
            </div>

            <!-- The outline built at ingestion time: summary, highlights and chapter navigation. -->
            <div v-if="showOutline" class="floating-ai__outline" data-testid="ai-outline">
              <p class="floating-ai__outline-summary">{{ outline.summary }}</p>

              <div v-if="outline.highlights.length" class="floating-ai__prompts floating-ai__citations">
                <button
                  v-for="highlight in outline.highlights"
                  :key="`${highlight.startSeconds}-${highlight.title}`"
                  class="floating-ai__prompt"
                  type="button"
                  :title="highlight.reason"
                  @click="jumpTo(highlight.startSeconds)"
                >
                  <i class="fa-solid fa-bolt"></i>
                  {{ formatTimestamp(highlight.startSeconds) }} {{ highlight.title }}
                </button>
              </div>

              <button
                v-for="(chapter, index) in outline.chapters"
                :key="`${chapter.startSeconds}-${index}`"
                class="floating-ai__chapter"
                type="button"
                :data-testid="`ai-chapter-${index}`"
                :class="{ 'floating-ai__chapter--active': index === activeChapterIndex }"
                :title="`跳转到 ${formatTimestamp(chapter.startSeconds)}`"
                @click="jumpTo(chapter.startSeconds)"
              >
                <span class="floating-ai__chapter-time">{{ formatTimestamp(chapter.startSeconds) }}</span>
                <span class="floating-ai__chapter-copy">
                  <strong>{{ chapter.title }}</strong>
                  <small>{{ chapter.summary }}</small>
                </span>
              </button>
            </div>

            <div v-show="!showOutline" class="floating-ai__messages">
              <article
                v-for="message in currentMessages"
                :key="message.id"
                class="floating-ai__message"
                :class="message.role === 'user' ? 'floating-ai__message--user' : 'floating-ai__message--assistant'"
              >
                <div class="floating-ai__message-avatar">
                  <i :class="message.role === 'user' ? 'fa-regular fa-user' : 'fa-solid fa-robot'"></i>
                </div>
                <div class="floating-ai__message-bubble">
                  <span class="floating-ai__message-label">{{ message.role === 'user' ? '你' : '助手' }}</span>
                  <p>{{ message.content }}</p>
                  <div
                    v-if="message.citations?.length"
                    class="floating-ai__prompts floating-ai__citations"
                    aria-label="回答依据的视频片段"
                  >
                    <button
                      v-for="citation in message.citations"
                      :key="`${citation.startSeconds}-${citation.endSeconds}`"
                      class="floating-ai__prompt"
                      type="button"
                      data-testid="story-ai-citation"
                      :title="`跳转到 ${formatTimestamp(citation.startSeconds)}`"
                      @click="jumpToCitation(citation)"
                    >
                      <i class="fa-solid fa-circle-play"></i>
                      {{ formatTimestamp(citation.startSeconds) }} {{ citation.title }}
                    </button>
                  </div>
                  <div
                    v-if="message.recommendations?.length"
                    class="floating-ai__recommendations"
                    aria-label="推荐影片"
                  >
                    <RouterLink
                      v-for="item in message.recommendations"
                      :key="item.id"
                      class="floating-ai__recommendation-card"
                      :data-testid="`recommendation-card-${item.id}`"
                      :to="{ name: 'watch', params: { id: item.id } }"
                      @click="closePanel"
                    >
                      <img :src="item.posterUrl" :alt="item.title">
                      <span class="floating-ai__recommendation-copy">
                        <strong>{{ item.title }}</strong>
                        <small>{{ item.year }} · {{ item.region }} · {{ item.quality }}</small>
                        <span class="floating-ai__recommendation-action">
                          查看详情
                          <i class="fa-solid fa-arrow-right"></i>
                        </span>
                      </span>
                    </RouterLink>
                  </div>
                </div>
              </article>

              <div v-if="isCurrentContextLoading" class="floating-ai__typing">
                <span></span>
                <span></span>
                <span></span>
              </div>
            </div>

            <div class="floating-ai__prompts">
              <button
                v-for="prompt in quickPrompts"
                :key="prompt"
                class="floating-ai__prompt"
                type="button"
                :disabled="isCurrentContextLoading"
                @click="usePrompt(prompt)"
              >
                {{ prompt }}
              </button>
            </div>

            <p v-if="currentErrorMessage" class="floating-ai__error">{{ currentErrorMessage }}</p>
          </div>

          <div class="floating-ai__composer">
            <textarea
              v-model="draft"
              :data-testid="currentMediaId ? 'story-ai-input' : 'recommendation-ai-input'"
              class="floating-ai__input"
              rows="3"
              maxlength="4000"
              :disabled="isCurrentContextLoading"
              :placeholder="inputPlaceholder"
              @keydown.enter.exact.prevent="submitMessage"
            />
            <div class="floating-ai__composer-footer">
              <span>{{ footerHint }}</span>
              <button
                class="floating-ai__send"
                :data-testid="currentMediaId ? 'story-ai-send' : 'recommendation-ai-send'"
                type="button"
                :disabled="isCurrentContextLoading || !draft.trim()"
                @click="submitMessage"
              >
                <i class="fa-solid fa-paper-plane"></i>
              </button>
            </div>
          </div>
        </section>
      </transition>

      <button
        class="floating-ai__bubble"
        :data-testid="currentMediaId ? 'story-ai-bubble' : 'recommendation-ai-bubble'"
        :class="{ 'floating-ai__bubble--dragging': isDragging }"
        :style="bubbleStyle"
        type="button"
        aria-label="打开 AI 助手"
        @pointerdown="handleBubblePointerDown"
        @click="handleBubbleClick"
      >
        <span class="floating-ai__bubble-halo"></span>
        <span class="floating-ai__bubble-core">
          <i class="fa-solid fa-robot"></i>
        </span>
      </button>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { chatWithAssistant, chatWithStoryAi } from '@/api/assistant'
import { useWatchStore } from '@/stores/watch'
import { buildPayloadMessages } from '@/utils/chat'
import { formatTimestamp } from '@/utils/formatters'

const BUBBLE_SIZE = 60
const VIEWPORT_MARGIN = 14
const PANEL_GAP = 14
const POSITION_STORAGE_KEY = 'streamflex-floating-ai-position'

const route = useRoute()
const watchStore = useWatchStore()
const isOpen = ref(false)
const isDragging = ref(false)
const draft = ref('')
const bubblePosition = ref({ x: 0, y: 0 })
const viewport = ref({ width: 0, height: 0 })
const panelMetrics = ref({ width: 360, height: 460 })
const panelRef = ref(null)
const scrollBodyRef = ref(null)
const conversations = ref({})
const loadingContextKeys = ref([])
const errors = ref({})
const pointerState = {
  id: null,
  startX: 0,
  startY: 0,
  originX: 0,
  originY: 0
}
const suppressClickUntil = ref(0)

const currentMediaId = computed(() => (
  route.name === 'watch' && route.params.id ? String(route.params.id) : ''
))

const currentMediaTitle = computed(() => {
  if (!currentMediaId.value) {
    return ''
  }
  return watchStore.detail?.media?.id === currentMediaId.value
    ? watchStore.detail.media.title
    : ''
})

const currentContextKey = computed(() => (
  currentMediaId.value ? `watch:${currentMediaId.value}` : `route:${String(route.name ?? route.path)}`
))

const currentMessages = computed(() => conversations.value[currentContextKey.value] ?? [])
const activeTab = ref('chat')
// The AI outline of the video being watched lives here instead of in a separate page section.
const outline = computed(() => {
  const current = watchStore.outline
  return currentMediaId.value && current?.ready && current.mediaId === currentMediaId.value ? current : null
})
const showOutline = computed(() => Boolean(outline.value) && activeTab.value === 'outline')
const activeChapterIndex = computed(() => {
  const second = watchStore.playbackSecond
  let active = -1
  ;(outline.value?.chapters ?? []).forEach((chapter, index) => {
    if (second > 0 && second >= chapter.startSeconds) {
      active = index
    }
  })
  return active
})
const isCurrentContextLoading = computed(() => loadingContextKeys.value.includes(currentContextKey.value))
const currentErrorMessage = computed(() => errors.value[currentContextKey.value] ?? '')

const contextLabel = computed(() => {
  if (currentMediaId.value) {
    return currentMediaTitle.value
      ? `当前影片：${currentMediaTitle.value}`
      : '当前影片上下文已接入'
  }

  return route.meta.title
    ? `当前页面：${route.meta.title}`
    : '当前页面：StreamFlex'
})

const quickPrompts = computed(() => {
  // After an answer, offer the follow-ups proposed for this video.
  const followUps = [...currentMessages.value]
    .reverse()
    .find((message) => message.role === 'assistant' && message.suggestions?.length)
    ?.suggestions
  if (currentMediaId.value && followUps?.length) {
    return followUps
  }
  const outlineQuestions = watchStore.outline?.suggestedQuestions
  if (currentMediaId.value && outlineQuestions?.length) {
    return outlineQuestions.slice(0, 3)
  }

  if (currentMediaId.value) {
    const title = currentMediaTitle.value ? `《${currentMediaTitle.value}》` : '这部内容'
    return [
      `按时间线概括${title}的内容`,
      `${title}的核心观点是什么`,
      '这段视频讲了哪些关键产品或技术'
    ]
  }

  return [
    '帮我推荐今晚适合看的内容',
    '新用户从哪里开始看比较好',
    '我想找轻松一点的剧集'
  ]
})

const inputPlaceholder = computed(() => (
  currentMediaId.value
    ? '比如：这部内容最大的看点是什么？'
    : '比如：帮我推荐一部节奏快的电影'
))

const footerHint = computed(() => (
  currentMediaId.value
    ? '会结合当前影片内容回答'
    : '可以问推荐、找片和平台内容'
))

const bubbleStyle = computed(() => ({
  left: `${bubblePosition.value.x}px`,
  top: `${bubblePosition.value.y}px`
}))

const panelStyle = computed(() => {
  const width = panelMetrics.value.width
  const height = panelMetrics.value.height
  const bubbleX = bubblePosition.value.x
  const bubbleY = bubblePosition.value.y
  const canOpenRight = bubbleX + BUBBLE_SIZE + PANEL_GAP + width <= viewport.value.width - VIEWPORT_MARGIN
  const shouldOpenRight = canOpenRight || bubbleX < viewport.value.width / 2

  let left = shouldOpenRight
    ? bubbleX + BUBBLE_SIZE + PANEL_GAP
    : bubbleX - width - PANEL_GAP
  left = clamp(left, VIEWPORT_MARGIN, Math.max(VIEWPORT_MARGIN, viewport.value.width - width - VIEWPORT_MARGIN))

  let top = bubbleY + (BUBBLE_SIZE / 2) - (height / 2)
  top = clamp(top, VIEWPORT_MARGIN, Math.max(VIEWPORT_MARGIN, viewport.value.height - height - VIEWPORT_MARGIN))

  return {
    left: `${left}px`,
    top: `${top}px`,
    transformOrigin: `${shouldOpenRight ? 'left' : 'right'} center`
  }
})

watch(
  currentContextKey,
  async () => {
    ensureConversation()
    draft.value = ''
    if (isOpen.value) {
      await nextTick()
      measurePanel()
      scrollToBottom()
    }
  },
  { immediate: true }
)

// Open on the outline until the viewer starts asking questions about this video.
watch(
  () => [currentContextKey.value, Boolean(outline.value)],
  () => {
    const asked = currentMessages.value.some((message) => message.role === 'user')
    activeTab.value = outline.value && !asked ? 'outline' : 'chat'
  },
  { immediate: true }
)

watch(currentMessages, async () => {
  if (!isOpen.value) {
    return
  }
  await nextTick()
  measurePanel()
  scrollToBottom()
}, { deep: true })

watch(isOpen, async (open) => {
  if (!open) {
    return
  }
  await nextTick()
  measurePanel()
  scrollToBottom()
})

onMounted(() => {
  syncViewport()
  bubblePosition.value = clampPosition(readStoredPosition() ?? defaultBubblePosition())
  window.addEventListener('resize', handleResize)
  window.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  window.removeEventListener('keydown', handleKeydown)
  removePointerListeners()
})

async function submitMessage() {
  const content = draft.value.trim()
  if (!content || isCurrentContextLoading.value) {
    return
  }

  ensureConversation()
  activeTab.value = 'chat'

  const contextKey = currentContextKey.value
  const mediaId = currentMediaId.value || null
  const userMessage = {
    id: createMessageId(),
    role: 'user',
    content
  }

  const nextMessages = [...(conversations.value[contextKey] ?? []), userMessage]
  setMessagesForContext(contextKey, nextMessages)
  clearErrorForContext(contextKey)
  draft.value = ''

  loadingContextKeys.value = [...loadingContextKeys.value, contextKey]
  try {
    const chatApi = mediaId ? chatWithStoryAi : chatWithAssistant
    const response = await chatApi({
      mediaId: mediaId || undefined,
      messages: buildPayloadMessages(nextMessages)
    })

    appendMessageForContext(contextKey, {
      id: createMessageId(),
      role: 'assistant',
      content: response.reply,
      recommendations: mediaId ? [] : (response.recommendations ?? []),
      citations: mediaId ? (response.citations ?? []) : [],
      suggestions: mediaId ? (response.suggestions ?? []) : []
    })
  } catch (error) {
    setMessagesForContext(contextKey, (conversations.value[contextKey] ?? []).map((message) => (
      message.id === userMessage.id ? { ...message, failed: true } : message
    )))
    setErrorForContext(contextKey, error.response?.data?.message ?? 'AI 助手暂时不可用，请稍后再试。')
  } finally {
    loadingContextKeys.value = loadingContextKeys.value.filter((key) => key !== contextKey)
  }
}

function jumpToCitation(citation) {
  watchStore.requestSeek(citation.startSeconds)
}

function jumpTo(seconds) {
  watchStore.requestSeek(seconds)
}

async function switchTab(tab) {
  activeTab.value = tab
  await nextTick()
  scrollToBottom()
}

function usePrompt(prompt) {
  draft.value = prompt
  submitMessage()
}

function handleBubbleClick() {
  if (Date.now() < suppressClickUntil.value) {
    return
  }

  isOpen.value = !isOpen.value
}

function handleBubblePointerDown(event) {
  if (event.pointerType === 'mouse' && event.button !== 0) {
    return
  }

  pointerState.id = event.pointerId
  pointerState.startX = event.clientX
  pointerState.startY = event.clientY
  pointerState.originX = bubblePosition.value.x
  pointerState.originY = bubblePosition.value.y
  isDragging.value = false

  window.addEventListener('pointermove', handlePointerMove)
  window.addEventListener('pointerup', handlePointerUp)
  window.addEventListener('pointercancel', handlePointerUp)
}

function handlePointerMove(event) {
  if (event.pointerId !== pointerState.id) {
    return
  }

  const deltaX = event.clientX - pointerState.startX
  const deltaY = event.clientY - pointerState.startY

  if (!isDragging.value && Math.hypot(deltaX, deltaY) > 6) {
    isDragging.value = true
  }

  if (!isDragging.value) {
    return
  }

  bubblePosition.value = clampPosition({
    x: pointerState.originX + deltaX,
    y: pointerState.originY + deltaY
  })
}

function handlePointerUp(event) {
  if (event.pointerId !== pointerState.id) {
    return
  }

  if (isDragging.value) {
    suppressClickUntil.value = Date.now() + 200
    persistPosition()
  }

  pointerState.id = null
  isDragging.value = false
  removePointerListeners()
}

function removePointerListeners() {
  window.removeEventListener('pointermove', handlePointerMove)
  window.removeEventListener('pointerup', handlePointerUp)
  window.removeEventListener('pointercancel', handlePointerUp)
}

function closePanel() {
  isOpen.value = false
}

function handleResize() {
  syncViewport()
  bubblePosition.value = clampPosition(bubblePosition.value)
  persistPosition()
  if (isOpen.value) {
    nextTick(() => {
      measurePanel()
    })
  }
}

function handleKeydown(event) {
  if (event.key === 'Escape' && isOpen.value) {
    isOpen.value = false
  }
}

function handlePanelWheel(event) {
  const scrollContainer = scrollBodyRef.value
  if (!scrollContainer) {
    return
  }

  const deltaY = event.deltaY
  if (deltaY === 0) {
    return
  }

  const target = event.target instanceof HTMLElement ? event.target : null
  const textarea = target?.closest('.floating-ai__input')
  if (textarea instanceof HTMLTextAreaElement) {
    const textareaCanScroll = textarea.scrollHeight > textarea.clientHeight
    const textareaAtTop = textarea.scrollTop <= 0
    const textareaAtBottom = Math.ceil(textarea.scrollTop + textarea.clientHeight) >= textarea.scrollHeight

    if (
      textareaCanScroll
      && ((deltaY < 0 && !textareaAtTop) || (deltaY > 0 && !textareaAtBottom))
    ) {
      event.stopPropagation()
      return
    }
  }

  const maxScrollTop = Math.max(0, scrollContainer.scrollHeight - scrollContainer.clientHeight)
  if (maxScrollTop <= 0) {
    event.preventDefault()
    return
  }

  scrollContainer.scrollTop = clamp(scrollContainer.scrollTop + deltaY, 0, maxScrollTop)
  event.preventDefault()
}

function ensureConversation() {
  const contextKey = currentContextKey.value
  if (conversations.value[contextKey]) {
    return
  }

  setMessagesForContext(contextKey, [buildWelcomeMessage()])
}

function buildWelcomeMessage() {
  if (currentMediaId.value) {
    const title = currentMediaTitle.value ? `《${currentMediaTitle.value}》` : '当前这部内容'
    return {
      id: createMessageId(),
      role: 'assistant',
      content: `我是这部视频的剧情 AI。可以依据${title}一次解析后保存在本地的摘要、梗概和章节，回答视频讲了什么；不会检索其他影片。`,
      localOnly: true
    }
  }

  return {
    id: createMessageId(),
    role: 'assistant',
    content: '我是 StreamFlex 助手。把我拖到任意位置后，随时都可以问我找片、推荐和站内内容。',
    localOnly: true
  }
}


function setMessagesForContext(contextKey, messages) {
  conversations.value = {
    ...conversations.value,
    [contextKey]: messages
  }
}

function appendMessageForContext(contextKey, message) {
  const previousMessages = conversations.value[contextKey] ?? []
  setMessagesForContext(contextKey, [...previousMessages, message])
}

function setErrorForContext(contextKey, message) {
  errors.value = {
    ...errors.value,
    [contextKey]: message
  }
}

function clearErrorForContext(contextKey) {
  if (!errors.value[contextKey]) {
    return
  }

  const nextErrors = { ...errors.value }
  delete nextErrors[contextKey]
  errors.value = nextErrors
}

function syncViewport() {
  viewport.value = {
    width: window.innerWidth,
    height: window.innerHeight
  }
}

function clampPosition(position) {
  const maxX = Math.max(VIEWPORT_MARGIN, viewport.value.width - BUBBLE_SIZE - VIEWPORT_MARGIN)
  const maxY = Math.max(VIEWPORT_MARGIN, viewport.value.height - BUBBLE_SIZE - VIEWPORT_MARGIN)

  return {
    x: clamp(position.x, VIEWPORT_MARGIN, maxX),
    y: clamp(position.y, VIEWPORT_MARGIN, maxY)
  }
}

function defaultBubblePosition() {
  return {
    x: Math.max(VIEWPORT_MARGIN, viewport.value.width - BUBBLE_SIZE - 24),
    y: Math.max(VIEWPORT_MARGIN, viewport.value.height - BUBBLE_SIZE - 30)
  }
}

function persistPosition() {
  localStorage.setItem(POSITION_STORAGE_KEY, JSON.stringify(bubblePosition.value))
}

function readStoredPosition() {
  try {
    const value = localStorage.getItem(POSITION_STORAGE_KEY)
    if (!value) {
      return null
    }

    const parsed = JSON.parse(value)
    if (typeof parsed?.x !== 'number' || typeof parsed?.y !== 'number') {
      return null
    }

    return parsed
  } catch {
    return null
  }
}

function measurePanel() {
  if (!panelRef.value) {
    return
  }

  panelMetrics.value = {
    width: panelRef.value.offsetWidth,
    height: panelRef.value.offsetHeight
  }
}

function scrollToBottom() {
  if (!scrollBodyRef.value) {
    return
  }
  // The outline reads from the top; a conversation follows its newest message.
  scrollBodyRef.value.scrollTop = showOutline.value ? 0 : scrollBodyRef.value.scrollHeight
}

function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max)
}

function createMessageId() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID()
  }
  return `msg-${Date.now()}-${Math.random().toString(16).slice(2)}`
}
</script>

<style scoped>
.floating-ai {
  position: fixed;
  inset: 0;
  z-index: 35;
  pointer-events: none;
}

.floating-ai__bubble,
.floating-ai__panel {
  pointer-events: auto;
}

.floating-ai__bubble {
  position: fixed;
  width: 60px;
  height: 60px;
  padding: 0;
  border: none;
  border-radius: 999px;
  background: transparent;
  cursor: grab;
  touch-action: none;
}

.floating-ai__bubble--dragging {
  cursor: grabbing;
}

.floating-ai__bubble-halo {
  position: absolute;
  inset: -4px;
  border-radius: inherit;
  background: radial-gradient(circle, rgba(56, 189, 248, 0.4), transparent 72%);
  animation: floating-ai-pulse 2.6s infinite ease-in-out;
}

.floating-ai__bubble-core {
  position: absolute;
  inset: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: inherit;
  color: white;
  font-size: 1.45rem;
  background:
    radial-gradient(circle at 28% 24%, rgba(255, 255, 255, 0.34), transparent 32%),
    linear-gradient(135deg, #0f172a, #1d4ed8 58%, #14b8a6);
  box-shadow: 0 16px 34px rgba(15, 23, 42, 0.24);
}

.floating-ai__panel {
  position: fixed;
  width: min(360px, calc(100vw - 24px));
  height: min(560px, calc(100vh - 28px));
  max-height: min(560px, calc(100vh - 28px));
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  gap: 0.8rem;
  padding: 1rem;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.72);
  border-radius: 28px;
  background:
    radial-gradient(circle at top right, rgba(96, 165, 250, 0.16), transparent 28%),
    rgba(255, 255, 255, 0.92);
  box-shadow: 0 28px 64px rgba(15, 23, 42, 0.22);
  backdrop-filter: blur(22px);
  overscroll-behavior: contain;
}

.floating-ai__panel-header {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 0.8rem;
}

.floating-ai__eyebrow {
  margin: 0;
  color: var(--text-soft);
  font-size: 0.78rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

.floating-ai__panel-header h2 {
  margin: 0.3rem 0 0;
  font-size: 1.2rem;
}

.floating-ai__close {
  width: 2.2rem;
  height: 2.2rem;
  flex-shrink: 0;
  border: none;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.08);
  color: var(--text-soft);
  cursor: pointer;
}

.floating-ai__context {
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
  width: fit-content;
  max-width: 100%;
  padding: 0.55rem 0.8rem;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.82);
  color: var(--text-subtle);
  font-size: 0.84rem;
  font-weight: 700;
}

.floating-ai__context span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.floating-ai__body {
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 0.8rem;
  overflow-y: auto;
  padding-right: 0.2rem;
  -ms-overflow-style: none;
  scrollbar-width: none;
  overscroll-behavior: contain;
}

.floating-ai__body::-webkit-scrollbar {
  width: 0;
  height: 0;
}

.floating-ai__messages {
  display: flex;
  flex-direction: column;
  gap: 0.7rem;
}

.floating-ai__message {
  display: grid;
  grid-template-columns: 2.4rem minmax(0, 1fr);
  gap: 0.7rem;
  align-items: start;
  min-width: 0;
}

.floating-ai__message-avatar {
  width: 2.4rem;
  height: 2.4rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  color: white;
  background: linear-gradient(135deg, var(--primary-soft), #14b8a6);
}

.floating-ai__message--user .floating-ai__message-avatar {
  background: linear-gradient(135deg, #334155, #111827);
}

.floating-ai__message-bubble {
  min-width: 0;
  padding: 0.8rem 0.9rem;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.88);
  border: 1px solid rgba(148, 163, 184, 0.12);
  overflow: visible;
}

.floating-ai__message--user .floating-ai__message-bubble {
  background: linear-gradient(135deg, rgba(15, 23, 42, 0.98), rgba(51, 65, 85, 0.94));
  color: white;
}

.floating-ai__message-label {
  display: inline-block;
  margin-bottom: 0.35rem;
  color: var(--text-soft);
  font-size: 0.78rem;
  font-weight: 800;
}

.floating-ai__message--user .floating-ai__message-label {
  color: rgba(255, 255, 255, 0.72);
}

.floating-ai__message-bubble p {
  margin: 0;
  white-space: pre-wrap;
  line-height: 1.65;
  font-size: 0.95rem;
}

.floating-ai__recommendations {
  display: grid;
  gap: 0.55rem;
  margin-top: 0.75rem;
}

.floating-ai__recommendation-card {
  display: grid;
  grid-template-columns: 4.2rem minmax(0, 1fr);
  gap: 0.65rem;
  padding: 0.55rem;
  border: 1px solid rgba(59, 130, 246, 0.14);
  border-radius: 15px;
  color: inherit;
  background: rgba(239, 246, 255, 0.78);
  text-decoration: none;
  transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
}

.floating-ai__recommendation-card:hover {
  transform: translateY(-1px);
  border-color: rgba(37, 99, 235, 0.32);
  box-shadow: 0 10px 22px rgba(37, 99, 235, 0.12);
}

.floating-ai__recommendation-card img {
  width: 4.2rem;
  height: 5.4rem;
  object-fit: cover;
  border-radius: 11px;
  background: rgba(148, 163, 184, 0.16);
}

.floating-ai__recommendation-copy {
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.24rem;
}

.floating-ai__recommendation-copy strong {
  display: -webkit-box;
  overflow: hidden;
  color: var(--text-main);
  font-size: 0.9rem;
  line-height: 1.35;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.floating-ai__recommendation-copy small {
  color: var(--text-soft);
  font-size: 0.75rem;
}

.floating-ai__recommendation-action {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  margin-top: auto;
  color: #1d4ed8;
  font-size: 0.78rem;
  font-weight: 800;
}

.floating-ai__typing {
  display: inline-flex;
  gap: 0.35rem;
  align-self: start;
  padding: 0.75rem 0.9rem;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.08);
}

.floating-ai__typing span {
  width: 0.5rem;
  height: 0.5rem;
  border-radius: 999px;
  background: var(--primary-soft);
  animation: floating-ai-bounce 1s infinite ease-in-out;
}

.floating-ai__typing span:nth-child(2) {
  animation-delay: 0.12s;
}

.floating-ai__typing span:nth-child(3) {
  animation-delay: 0.24s;
}

.floating-ai__prompts {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.floating-ai__citations {
  margin-top: 0.6rem;
}

.floating-ai__tabs .floating-ai__prompt {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding-inline: 0.9rem;
  font-weight: 700;
}

.floating-ai__prompt.floating-ai__prompt--active {
  border-color: transparent;
  background: linear-gradient(135deg, var(--primary), var(--primary-hover));
  color: white;
  box-shadow: 0 12px 22px rgba(15, 23, 42, 0.16);
}

.floating-ai__outline {
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
}

.floating-ai__outline .floating-ai__citations {
  margin-top: 0;
}

.floating-ai__outline-summary {
  margin: 0;
  padding: 0.8rem 0.9rem;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.82);
  color: var(--text-subtle);
  font-size: 0.92rem;
  line-height: 1.7;
}

.floating-ai__chapter {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 0.7rem;
  padding: 0.7rem 0.8rem;
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.82);
  color: var(--text-main);
  text-align: left;
  cursor: pointer;
  transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
}

.floating-ai__chapter:hover {
  transform: translateY(-1px);
  box-shadow: 0 10px 22px rgba(15, 23, 42, 0.08);
}

.floating-ai__chapter--active {
  border-color: rgba(37, 99, 235, 0.28);
  box-shadow: 0 10px 22px rgba(37, 99, 235, 0.12);
}

.floating-ai__chapter-time {
  align-self: start;
  padding: 0.2rem 0.55rem;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.06);
  color: var(--primary-soft);
  font-size: 0.8rem;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.floating-ai__chapter-copy {
  display: grid;
  gap: 0.25rem;
  min-width: 0;
}

.floating-ai__chapter-copy strong {
  font-size: 0.92rem;
}

.floating-ai__chapter-copy small {
  display: -webkit-box;
  overflow: hidden;
  color: var(--text-soft);
  font-size: 0.82rem;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  line-clamp: 3;
}

.floating-ai__citations .floating-ai__prompt {
  color: var(--primary-soft);
  font-weight: 700;
}

.floating-ai__prompt {
  min-height: 2rem;
  padding: 0.5rem 0.7rem;
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.82);
  color: var(--text-subtle);
  cursor: pointer;
  font-size: 0.84rem;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}

.floating-ai__prompt:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 10px 22px rgba(15, 23, 42, 0.08);
}

.floating-ai__prompt:disabled {
  opacity: 0.6;
  cursor: wait;
}

.floating-ai__error {
  margin: 0;
  padding: 0.7rem 0.8rem;
  border-radius: 14px;
  background: rgba(254, 242, 242, 0.96);
  color: #b91c1c;
  font-size: 0.9rem;
  font-weight: 600;
}

.floating-ai__composer {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
  min-height: 0;
}

.floating-ai__input {
  width: 100%;
  min-height: 88px;
  padding: 0.85rem 0.95rem;
  border: 1px solid rgba(148, 163, 184, 0.22);
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.9);
  color: var(--text-main);
  outline: none;
  resize: none;
}

.floating-ai__input:focus {
  border-color: rgba(59, 130, 246, 0.38);
  box-shadow: 0 0 0 4px rgba(59, 130, 246, 0.12);
}

.floating-ai__composer-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.8rem;
}

.floating-ai__composer-footer span {
  color: var(--text-soft);
  font-size: 0.84rem;
}

.floating-ai__send {
  width: 2.7rem;
  height: 2.7rem;
  flex-shrink: 0;
  border: none;
  border-radius: 16px;
  background: linear-gradient(135deg, #0f172a, #1d4ed8);
  color: white;
  cursor: pointer;
  box-shadow: 0 14px 28px rgba(15, 23, 42, 0.2);
}

.floating-ai__send:disabled {
  opacity: 0.55;
  cursor: wait;
  box-shadow: none;
}

.floating-ai-panel-enter-active,
.floating-ai-panel-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}

.floating-ai-panel-enter-from,
.floating-ai-panel-leave-to {
  opacity: 0;
  transform: scale(0.92);
}

@keyframes floating-ai-pulse {
  0%,
  100% {
    transform: scale(1);
    opacity: 0.55;
  }

  50% {
    transform: scale(1.06);
    opacity: 0.9;
  }
}

@keyframes floating-ai-bounce {
  0%,
  80%,
  100% {
    transform: translateY(0);
    opacity: 0.45;
  }

  40% {
    transform: translateY(-4px);
    opacity: 1;
  }
}

@media (max-width: 560px) {
  .floating-ai__panel {
    width: calc(100vw - 20px);
    height: min(560px, calc(100vh - 20px));
    max-height: calc(100vh - 20px);
    padding: 0.9rem;
    border-radius: 24px;
  }

  .floating-ai__composer-footer {
    align-items: stretch;
    flex-direction: column;
  }

  .floating-ai__send {
    width: 100%;
  }
}
</style>
