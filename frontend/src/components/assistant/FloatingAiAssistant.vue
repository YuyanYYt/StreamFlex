<template>
  <Teleport to="body">
    <div class="floating-ai" :class="{ 'floating-ai--open': isOpen }">
      <transition name="floating-ai-panel">
        <section
          v-if="isOpen"
          ref="panelRef"
          id="streamflex-assistant-panel"
          class="floating-ai__panel"
          role="dialog"
          aria-labelledby="streamflex-assistant-title"
          :style="panelStyle"
          @wheel="handlePanelWheel"
        >
          <header class="floating-ai__panel-header">
            <div class="floating-ai__heading">
              <p class="floating-ai__eyebrow"><span></span> STREAMFLEX / AI</p>
              <h2 id="streamflex-assistant-title">{{ currentMediaId ? '剧情助手' : '找片助手' }}</h2>
            </div>
            <div class="floating-ai__header-tools">
              <button
                v-if="currentMessages.length > 1"
                class="floating-ai__reset"
                type="button"
                aria-label="清空当前对话"
                title="清空当前对话"
                :disabled="isCurrentContextLoading"
                @click="resetCurrentConversation"
              >
                <i class="fa-solid fa-rotate-left" aria-hidden="true"></i>
              </button>
              <button
                ref="closeRef"
                class="floating-ai__close"
                type="button"
                aria-label="收起聊天助手"
                @click="closePanel"
              >
                <i class="fa-solid fa-xmark"></i>
              </button>
            </div>
          </header>

          <div ref="scrollBodyRef" class="floating-ai__body">
            <AssistantLab :busy="isCurrentContextLoading" />
            <div class="floating-ai__context">
              <i :class="currentMediaId ? 'fa-solid fa-clapperboard' : 'fa-solid fa-compass'"></i>
              <span>{{ contextLabel }}</span>
            </div>

            <div class="floating-ai__messages">
              <article
                v-for="message in currentMessages"
                :key="message.id"
                class="floating-ai__message"
                :class="message.role === 'user' ? 'floating-ai__message--user' : 'floating-ai__message--assistant'"
              >

                <div class="floating-ai__message-bubble">
                  <span class="floating-ai__message-label">{{ message.role === 'user' ? '你' : 'StreamFlex AI' }}</span>
                  <AssistantMarkdown
                    v-if="message.role === 'assistant' && !message.localOnly"
                    :content="message.content"
                    :citations="message.citations"
                    @seek="jumpTo"
                  />
                  <p v-else>{{ message.content }}</p>
                  <div
                    v-if="message.citations?.length"
                    class="floating-ai__clips"
                    role="group"
                    aria-label="相关片段"
                  >
                    <button
                      v-for="citation in citationCards(message.citations)"
                      :key="citation.id ?? `${citation.startSeconds}-${citation.endSeconds}`"
                      class="floating-ai__clip-card"
                      type="button"
                      data-testid="story-ai-citation"
                      :aria-label="`回看 ${citation.title} ${clipTime(citation)}`"
                      @click="jumpTo(citation.startSeconds)"
                    >
                      <span class="floating-ai__clip-preview" aria-hidden="true">
                        <img v-if="citation.thumbnail?.startsWith('data:image/jpeg;base64,')" :src="citation.thumbnail" alt="">
                        <i class="fa-solid fa-play"></i>
                      </span>
                      <span class="floating-ai__clip-details">
                        <strong :title="citation.title">{{ citation.title }}</strong>
                        <small>{{ clipTime(citation) }}</small>
                      </span>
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
                      <img :src="archivePoster(item)" :alt="item.title">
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

              <p v-if="isCurrentContextLoading" class="floating-ai__typing" role="status">
                <i></i>{{ currentMediaId ? '正在回看相关片段…' : '正在检索片库…' }}
              </p>
            </div>

            <div class="floating-ai__prompts">
              <button
                v-for="prompt in quickPrompts"
                :key="prompt"
                class="floating-ai__prompt"
                type="button"
                :disabled="inputUnavailable || isCurrentContextLoading"
                @click="usePrompt(prompt)"
              >
                <span>{{ prompt }}</span><i aria-hidden="true" class="fa-solid fa-arrow-right"></i>
              </button>
            </div>

            <p v-if="currentErrorMessage" class="floating-ai__error">{{ currentErrorMessage }}</p>
          </div>

          <div class="floating-ai__composer">
            <textarea
              v-model="draft"
              :data-testid="currentMediaId ? 'story-ai-input' : 'recommendation-ai-input'"
              class="floating-ai__input"
              rows="2"
              aria-label="输入你的问题"
              maxlength="4000"
              :disabled="inputUnavailable || isCurrentContextLoading"
              :placeholder="inputPlaceholder"
              @keydown.enter.exact="submitOnEnter"
            />
            <div class="floating-ai__composer-footer">
              <span>{{ footerHint }}</span>
              <button
                class="floating-ai__send"
                aria-label="发送问题"
                :data-testid="currentMediaId ? 'story-ai-send' : 'recommendation-ai-send'"
                type="button"
                :disabled="inputUnavailable || isCurrentContextLoading || !draft.trim()"
                @click="submitMessage"
              >
                <i class="fa-solid fa-arrow-up"></i>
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
        ref="bubbleRef"
        :aria-label="isOpen ? '收起 AI 助手' : '打开 AI 助手'"
        :aria-expanded="isOpen"
        :aria-controls="isOpen ? 'streamflex-assistant-panel' : undefined"
        @pointerdown="handleBubblePointerDown"
        @click="handleBubbleClick"
      >
        <SignalSculpture class="floating-ai__bubble-art" compact />
        <span class="floating-ai__bubble-label" aria-hidden="true">AI</span>
      </button>
    </div>
  </Teleport>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { chatWithAssistant, chatWithStoryAi } from '@/api/assistant'
import AssistantLab from './AssistantLab.vue'
import SignalSculpture from './SignalSculpture.vue'
import AssistantMarkdown from '@/components/assistant/AssistantMarkdown.vue'
import { useWatchStore } from '@/stores/watch'
import { buildPayloadMessages } from '@/utils/chat'
import { citationCards } from '@/utils/citationCards'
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
const panelMetrics = ref({ width: 410, height: 610 })
const closeRef = ref(null)
const bubbleRef = ref(null)
const panelRef = ref(null)
const scrollBodyRef = ref(null)
const conversations = ref({})
const loadingContextKeys = ref([])
const errors = ref({})
const storyRequests = new Map()
const pointerState = {
  id: null,
  startX: 0,
  startY: 0,
  originX: 0,
  originY: 0
}
const suppressClickUntil = ref(0)
const storedAnchor = ref(null)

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

const currentDetail = computed(() => watchStore.detail?.media?.id === currentMediaId.value ? watchStore.detail : null)
const currentContextKey = computed(() => (
  currentMediaId.value
    ? JSON.stringify(['watch', currentMediaId.value, currentDetail.value?.playbackRevision, currentDetail.value?.locked, watchStore.playbackDigest])
    : 'route:' + String(route.name ?? route.path)
))

const currentMessages = computed(() => conversations.value[currentContextKey.value] ?? [])
const outline = computed(() => {
  const current = watchStore.outline
  return currentMediaId.value && current?.ready && current.mediaId === currentMediaId.value ? current : null
})
const isCurrentContextLoading = computed(() => loadingContextKeys.value.includes(currentContextKey.value))
const currentErrorMessage = computed(() => errors.value[currentContextKey.value] ?? '')

const contextLabel = computed(() => {
  if (currentMediaId.value) {
    return currentMediaTitle.value
      ? `当前影片：${currentMediaTitle.value}`
      : '正在读取影片…'
  }

  return route.meta.title
    ? `当前页面：${route.meta.title}`
    : '当前页面：StreamFlex'
})

const inputUnavailable = computed(() => Boolean(currentMediaId.value && (!currentDetail.value || currentDetail.value.locked)))

const quickPrompts = computed(() => {
  // After an answer, offer the follow-ups proposed for this video.
  const followUps = [...currentMessages.value]
    .reverse()
    .find((message) => message.role === 'assistant' && message.suggestions?.length)
    ?.suggestions
  if (currentMediaId.value && followUps?.length) {
    return followUps
  }
  const outlineQuestions = outline.value?.suggestedQuestions
  if (currentMediaId.value && outlineQuestions?.length) {
    return outlineQuestions.slice(0, 3)
  }

  if (currentMediaId.value) {
    const title = currentMediaTitle.value ? `《${currentMediaTitle.value}》` : '这部内容'
    return [
      `按时间线概括${title}的内容`,
      `${title}的核心观点是什么`,
      '有哪些前后的片段可以解释这个结果？'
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
    ? '比如：哪几个片段能解释这个结果？'
    : '比如：帮我推荐一部节奏快的电影'
))

const footerHint = computed(() => {
  if (inputUnavailable.value) return currentDetail.value?.locked ? '解锁影片后即可提问' : '正在读取影片…'
  return 'Enter 发送 · Shift + Enter 换行'
})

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
    await nextTick()
    if (document.activeElement === document.body) bubbleRef.value?.focus({ preventScroll: true })
    return
  }
  await nextTick()
  closeRef.value?.focus({ preventScroll: true })
  measurePanel()
  scrollToBottom()
})

onMounted(() => {
  syncViewport()
  storedAnchor.value = readStoredAnchor()
  bubblePosition.value = clampPosition(resolveAnchoredPosition(storedAnchor.value))
  window.addEventListener('resize', handleResize)
  window.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  window.removeEventListener('keydown', handleKeydown)
  removePointerListeners()
  for (const controller of storyRequests.values()) controller.abort()
})

function submitOnEnter(event) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  submitMessage()
}

async function submitMessage() {
  const content = draft.value.trim()
  if (!content || isCurrentContextLoading.value || (currentMediaId.value && (!currentDetail.value || currentDetail.value.locked))) {
    return
  }
  if (currentMediaId.value && watchStore.storyPlaybackNotice) {
    setErrorForContext(currentContextKey.value, watchStore.storyPlaybackNotice)
    return
  }

  ensureConversation()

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
    const payload = { mediaId: mediaId || undefined, playbackDigest: mediaId ? watchStore.playbackDigest : undefined,
      messages: buildPayloadMessages(nextMessages) }
    let response
    if (mediaId) {
      const controller = new AbortController()
      storyRequests.set(contextKey, controller)
      response = await chatWithStoryAi(payload, controller.signal)
      if (controller.signal.aborted) return
    } else {
      response = await chatWithAssistant(payload)
    }

    appendMessageForContext(contextKey, {
      id: createMessageId(),
      role: 'assistant',
      content: response.reply,
      recommendations: mediaId ? [] : (response.recommendations ?? []),
      citations: mediaId ? (response.citations ?? []) : [],
      suggestions: mediaId ? (response.suggestions ?? []) : []
    })
  } catch (error) {
    if (error.code === 'ERR_CANCELED') return
    setMessagesForContext(contextKey, (conversations.value[contextKey] ?? []).map((message) => (
      message.id === userMessage.id ? { ...message, failed: true } : message
    )))
    setErrorForContext(contextKey, error.response?.data?.message ?? 'AI 助手暂时不可用，请稍后再试。')
  } finally {
    storyRequests.delete(contextKey)
    loadingContextKeys.value = loadingContextKeys.value.filter((key) => key !== contextKey)
  }
}

function jumpTo(seconds) {
  watchStore.requestSeek(seconds)
  if (window.matchMedia('(max-width: 550px)').matches) closePanel()
}

function resetCurrentConversation() {
  const key = currentContextKey.value
  delete conversations.value[key]
  clearErrorForContext(key)
  ensureConversation()
}

function clipTime({ startSeconds, endSeconds }) {
  return `${formatTimestamp(Math.floor(startSeconds))}–${formatTimestamp(Math.ceil(endSeconds))}`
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
  bubblePosition.value = clampPosition(resolveAnchoredPosition(storedAnchor.value))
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
    const name = currentMediaTitle.value?.trim()
    const title = name && !/^《.*》$/u.test(name) ? `《${name}》` : name || '这部影片'
    return {
      id: createMessageId(),
      role: 'assistant',
      content: `想聊聊${title}的哪一幕？我可以回看相关片段，并把对应的时间点交给你。`,
      localOnly: true
    }
  }

  return {
    id: createMessageId(),
    role: 'assistant',
    content: '今晚想看什么？告诉我你喜欢的类型、想看的片长，或刚看完的一部电影。',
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
  const { width, height } = viewport.value
  const { x, y } = bubblePosition.value
  const fromRight = x + BUBBLE_SIZE / 2 >= width / 2
  const fromBottom = y + BUBBLE_SIZE / 2 >= height / 2
  const anchor = {
    version: 2,
    sideX: fromRight ? 'right' : 'left',
    offsetX: fromRight ? Math.max(VIEWPORT_MARGIN, width - BUBBLE_SIZE - x) : x,
    sideY: fromBottom ? 'bottom' : 'top',
    offsetY: fromBottom ? Math.max(VIEWPORT_MARGIN, height - BUBBLE_SIZE - y) : y
  }
  storedAnchor.value = anchor
  try {
    localStorage.setItem(POSITION_STORAGE_KEY, JSON.stringify(anchor))
  } catch {
    // Keep the position in this tab when browser storage is unavailable.
  }
}

function resolveAnchoredPosition(anchor) {
  if (!anchor) {
    return defaultBubblePosition()
  }
  const { width, height } = viewport.value
  const x = anchor.sideX === 'right' ? width - BUBBLE_SIZE - anchor.offsetX : anchor.offsetX
  const y = anchor.sideY === 'bottom' ? height - BUBBLE_SIZE - anchor.offsetY : anchor.offsetY
  return { x, y }
}

function readStoredAnchor() {
  try {
    const value = localStorage.getItem(POSITION_STORAGE_KEY)
    if (!value) {
      return null
    }

    const parsed = JSON.parse(value)
    if (parsed?.version !== 2 || typeof parsed.offsetX !== 'number' || typeof parsed.offsetY !== 'number') {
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
  scrollBodyRef.value.scrollTop = currentMessages.value.length > 1 ? scrollBodyRef.value.scrollHeight : 0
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

<style scoped src="@/components/assistant/floating-assistant.css"></style>
