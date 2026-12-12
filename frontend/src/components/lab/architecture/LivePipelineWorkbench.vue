<template>
  <section id="lab-live-workbench" class="wb-section" aria-labelledby="wb-heading">
    <div class="sec-wrap">
      <!-- Section Header -->
      <div class="wb-head">
        <div>
          <p class="wb-eyebrow">01 // EMBEDDED VIDEO &amp; REAL-TIME PIPELINE TELEMETRY</p>
          <h2 id="wb-heading">实片内嵌问答 · 三阀门全链路动态追踪台</h2>
          <p class="wb-lead">
            左侧直连本地已建库正片流（支持原片毫秒级寻址与 Q6 核验窗口高亮），右侧同步映射
            <code>Q1 → Q8</code> 每个阶段的真实输入输出包、耗时分布与短语级跳播引文。
          </p>
        </div>

        <!-- Mode Switcher: Replay vs Live AI -->
        <div class="wb-mode-switch" role="tablist" aria-label="演示运行模式">
          <button
            type="button"
            role="tab"
            class="wb-mode-btn"
            :class="{ 'is-active': runMode === 'replay' }"
            :aria-selected="runMode === 'replay'"
            @click="switchMode('replay')"
          >
            <i class="fa-solid fa-bolt"></i>
            <span>实测轨迹动态回放（零等待）</span>
          </button>
          <button
            type="button"
            role="tab"
            class="wb-mode-btn"
            :class="{ 'is-active': runMode === 'live' }"
            :aria-selected="runMode === 'live'"
            @click="switchMode('live')"
          >
            <i class="fa-solid fa-satellite-dish"></i>
            <span>真实在线推理（Live 8090）</span>
          </button>
        </div>
      </div>

      <!-- Film Selector Strip -->
      <div class="wb-film-bar" role="group" aria-label="选择已建库演示影片">
        <button
          v-for="film in films"
          :key="film.id"
          type="button"
          class="film-chip"
          :class="{ 'is-active': selectedFilmId === film.id }"
          @click="selectFilm(film.id)"
        >
          <img :src="film.posterUrl" :alt="film.title" class="film-chip__poster" />
          <div class="film-chip__meta">
            <div class="film-chip__title-row">
              <strong>{{ film.shortTitle }}</strong>
              <span class="film-chip__quality">{{ film.quality }}</span>
            </div>
            <div class="film-chip__stats">
              <span>{{ film.stats.frames }}</span>
              <span>·</span>
              <span>{{ film.stats.events }}</span>
              <span>·</span>
              <span>{{ film.stats.entities }}</span>
            </div>
          </div>
        </button>
      </div>

      <!-- Replay Case Selector OR Live Prompt Composer -->
      <div v-if="runMode === 'replay'" class="wb-control-deck">
        <div class="preset-list" role="listbox" aria-label="典型实测轨迹预设">
          <button
            v-for="trace in traces"
            :key="trace.id"
            type="button"
            class="preset-card"
            :class="{ 'is-active': activeTraceId === trace.id }"
            @click="selectTrace(trace.id, true)"
          >
            <div class="preset-card__top">
              <span class="preset-badge">{{ trace.badge }}</span>
              <span class="preset-speedup">{{ trace.featureTag }}</span>
            </div>
            <strong class="preset-card__q">“{{ trace.question }}”</strong>
            <small class="preset-card__sub">{{ trace.title }}</small>
          </button>
        </div>

        <div class="replay-toolbar">
          <div class="replay-toolbar__left">
            <button type="button" class="ctrl-btn ctrl-btn--primary" @click="toggleReplay">
              <i :class="isReplaying ? 'fa-solid fa-pause' : 'fa-solid fa-play'"></i>
              <span>{{ isReplaying ? '暂停流转' : (replayFinished ? '重新推演全链路' : '继续推演') }}</span>
            </button>
            <button type="button" class="ctrl-btn" :disabled="isReplaying" @click="stepForward">
              <i class="fa-solid fa-forward-step"></i>
              <span>单步推进</span>
            </button>
            <button type="button" class="ctrl-btn" @click="finishReplayInstantly">
              <i class="fa-solid fa-forward-fast"></i>
              <span>直达终态</span>
            </button>
          </div>

          <div class="replay-toolbar__right">
            <div class="speed-seg" role="group" aria-label="回放倍速">
              <button
                v-for="spd in [1, 1.8, 3]"
                :key="spd"
                type="button"
                class="speed-btn"
                :class="{ 'is-active': replaySpeed === spd }"
                @click="replaySpeed = spd"
              >
                {{ spd }}×
              </button>
            </div>
            <label class="autoseek-toggle">
              <input v-model="autoSeekVideo" type="checkbox" />
              <span>阶段联动跳帧</span>
            </label>
          </div>
        </div>
      </div>

      <!-- Live AI Mode Input Deck -->
      <div v-else class="wb-live-deck">
        <div class="live-quick-row">
          <span class="live-quick-label">快捷实测提问：</span>
          <button
            v-for="q in currentFilm.quickQuestions"
            :key="q"
            type="button"
            class="quick-q-pill"
            :disabled="liveBusy"
            @click="submitLiveQuestion(q)"
          >
            {{ q }}
          </button>
        </div>

        <form class="live-form" @submit.prevent="submitLiveQuestion(liveDraft)">
          <div class="live-input-wrap">
            <span class="live-prompt-prefix">Q // {{ currentFilm.shortTitle }} @ {{ formatTime(currentTime) }}</span>
            <input
              v-model="liveDraft"
              type="text"
              class="live-input"
              :disabled="liveBusy"
              placeholder="输入任意关于当前影片人物、因果、台词或特定时刻画面的问题…"
            />
          </div>
          <button v-if="!liveBusy" type="submit" class="ctrl-btn ctrl-btn--primary" :disabled="!liveDraft.trim()">
            <i class="fa-solid fa-paper-plane"></i>
            <span>发送至三阀门引擎</span>
          </button>
          <button v-else type="button" class="ctrl-btn ctrl-btn--danger" @click="cancelLiveRequest">
            <i class="fa-solid fa-stop"></i>
            <span>中止请求 ({{ liveElapsed.toFixed(1) }}s)</span>
          </button>
        </form>
        <p v-if="liveError" class="live-error-banner" role="alert">
          <i class="fa-solid fa-triangle-exclamation"></i>
          <span>{{ liveError }}</span>
        </p>
      </div>

      <!-- Strict 2x2 Bento Grid: Row 1 (Monitor == Signal Console), Row 2 (Citations == Grounded Answer) -->
      <div class="wb-main-grid">
        <!-- CELL (1, 1): Embedded Real Video Monitor + Evidence Timeline -->
        <div
          class="monitor-frame"
          :class="{
            'is-reviewing': activeReviewBanner,
            'is-playing': isPlaying
          }"
          :style="ambilightVars"
        >
            <!-- Top Optical Monitor HUD -->
            <div class="monitor-hud-top">
              <div class="monitor-hud-left">
                <span class="rec-dot" :class="{ 'is-amber': activeReviewBanner }"></span>
                <span class="hud-code">{{ activeReviewBanner ? (activeReviewBanner.topHudCode || 'Q6 SOURCE REVIEW // REAL WINDOW') : 'STREAM VERIFIED' }}</span>
                <span class="hud-sha">SHA256:{{ currentFilm.sha256Short }}</span>
              </div>
              <div class="monitor-hud-right">
                <span class="hud-timecode">{{ formatTimePrecise(currentTime) }} / {{ currentFilm.durationLabel }}</span>
              </div>
            </div>

            <!-- Real Video Stage -->
            <div class="monitor-screen">
              <video
                v-if="playbackUrl"
                :key="playbackUrl"
                ref="videoRef"
                controls
                playsinline
                preload="metadata"
                :muted="videoMutedForAuto"
                :poster="currentFilm.posterUrl"
                :src="playbackUrl"
                @loadedmetadata="onLoadedMetadata"
                @timeupdate="onTimeUpdate"
                @play="onPlay"
                @pause="onPause"
                @ended="onPause"
                @volumechange="onVolumeChange"
                @error="reportPlaybackError"
              />
              <div v-else class="monitor-placeholder">
                <img :src="currentFilm.posterUrl" :alt="currentFilm.title" />
                <div class="monitor-placeholder__overlay">
                  <span class="hud-code">{{ playbackError || '正在协商流媒体签名令牌…' }}</span>
                  <button v-if="playbackError" type="button" class="ctrl-btn" @click="retryPlayback">重试连接</button>
                </div>
              </div>

              <!-- Q6 Source Review Optical Reticle Overlay -->
              <transition name="hud-fade">
                <div v-if="activeReviewBanner" class="review-reticle" aria-live="polite">
                  <div class="review-reticle__corners" aria-hidden="true"></div>
                  <div class="review-reticle__badge">
                    <span class="review-tag">Q6 定点原片核验激活</span>
                    <strong>{{ activeReviewBanner.hudLabel }}</strong>
                    <p>{{ activeReviewBanner.observation }}</p>
                  </div>
                </div>
              </transition>
            </div>

            <!-- Interactive Evidence & Citation Timeline Scrubber -->
            <div class="evidence-timeline">
              <div class="evidence-timeline__head">
                <span>EVIDENCE TIMELINE // 全片证据与核验锚点分布</span>
                <span class="evidence-timeline__legend">
                  <span><i class="lg-dot lg-dot--cite"></i>正片引文 ({{ displayedCitations.length }})</span>
                  <span><i class="lg-dot lg-dot--review"></i>{{ reviewLegendLabel }}</span>
                </span>
              </div>
              <div class="evidence-timeline__track" @click="onTimelineTrackClick">
                <div class="evidence-timeline__playhead" :style="{ left: `${playheadPercent}%` }"></div>

                <!-- True-scale Q6 real review window(s) calibrated strictly to backend [leftMs, rightMs] -->
                <div
                  v-for="win in displayedReviewWindows"
                  :key="win.id"
                  class="evidence-timeline__review-band"
                  :class="{ 'is-running': win.status === 'running' }"
                  :style="computeReviewBandStyle(win)"
                  :title="win.hudLabel"
                  @click.stop="seekVideo(win.startSeconds, true)"
                ></div>
                <button
                  v-for="win in displayedReviewWindows"
                  :key="`${win.id}-callout`"
                  type="button"
                  class="evidence-timeline__review-callout"
                  :class="{ 'is-running': win.status === 'running' }"
                  :style="computeReviewCalloutStyle(win)"
                  :title="win.hudLabel"
                  @click.stop="seekVideo(win.startSeconds, true)"
                >
                  <span>Q6 · {{ formatTime(win.startSeconds) }}–{{ formatTime(win.endSeconds) }}</span>
                </button>

                <!-- Citation markers (staggered 2-lane anti-overlap + amber Q6 review pin) -->
                <button
                  v-for="pin in timelinePins"
                  :key="pin.id"
                  type="button"
                  class="evidence-timeline__pin"
                  :class="{
                    'is-near': Math.abs(currentTime - pin.startSeconds) < 8,
                    'is-review-pin': pin.isReview,
                    'is-lane-top': pin.hasOverlap && pin.lane === 0,
                    'is-lane-bot': pin.hasOverlap && pin.lane === 1
                  }"
                  :style="{ left: `${pin.displayLeftPct}%` }"
                  :title="`[${pin.id}] ${formatTime(pin.startSeconds)}–${formatTime(pin.endSeconds)} · ${pin.title}`"
                  @click.stop="seekVideo(pin.startSeconds, true)"
                >
                  <span>{{ pin.id }}</span>
                </button>
              </div>
            </div>
        </div>

        <!-- CELL (1, 2): Unified Pipeline Signal Console (Flush with Video Monitor!) -->
        <div class="pipe-console-card">
          <div class="pipe-summary-bar">
            <div class="pipe-summary-bar__question">
              <span class="q-badge">当前问题</span>
              <strong>{{ activeQuestionText }}</strong>
            </div>
            <div class="pipe-summary-bar__metrics">
              <div class="mini-stat">
                <span>执行路径</span>
                <strong>{{ activeBranchLabel }}</strong>
              </div>
              <div class="mini-stat mini-stat--accent">
                <span>端到端耗时</span>
                <strong>{{ displayedElapsedLabel }}</strong>
              </div>
              <div class="mini-stat">
                <span>关联跳帧锚点</span>
                <strong>{{ displayedCitations.length }} 处原片时段</strong>
              </div>
            </div>
          </div>

          <WorkbenchSignalGraph
            :steps="displayedSteps"
            :active-step-index="runMode === 'replay' ? currentStepIndex : liveStageIdx"
            :live-status="liveStatus"
            :stage-seconds="liveStageSeconds"
            :finished="answerReady"
            :selected-module-id="selectedGraphModuleId"
            @select-module="onSelectGraphModule"
          />

          <div v-if="inspectedStep" class="packet-inspector">
            <div class="packet-inspector__head">
              <span class="packet-inspector__title">
                <i class="fa-solid fa-terminal"></i>
                {{ inspectedStep.moduleId }} · {{ inspectedStep.title }}
              </span>
              <div class="packet-inspector__actions">
                <button type="button" class="json-toggle-btn" @click="showRawPacket = !showRawPacket">
                  {{ showRawPacket ? '收起 JSON' : '查看 JSON 载荷' }}
                </button>
                <button
                  type="button"
                  class="blueprint-jump-btn"
                  @click="$emit('inspect-blueprint-node', inspectedStep.moduleId)"
                >
                  总图定位 {{ inspectedStep.moduleId }} ↗
                </button>
              </div>
            </div>
            <p class="packet-inspector__desc">{{ inspectedStep.detail }}</p>
            <pre v-if="showRawPacket" class="packet-inspector__code"><code>{{ JSON.stringify(inspectedStep.packet, null, 2) }}</code></pre>
          </div>
        </div>

        <!-- CELL (2, 1): Clickable Citation Filmstrip Cards (Locked Equal Height with Answer!) -->
        <div class="citation-rack">
          <div class="citation-rack__head">
            <span>#CLIP-C* // 帧级可回查证据卡（点击即刻跳转原片）</span>
            <span>{{ displayedCitations.length }} 个绑定时段</span>
          </div>

          <div v-if="displayedCitations.length" class="citation-rack__grid">
            <button
              v-for="cite in displayedCitations"
              :key="cite.id"
              type="button"
              class="cite-card"
              :class="{ 'is-active': Math.abs(currentTime - cite.startSeconds) < 6 }"
              @click="seekVideo(cite.startSeconds, true)"
            >
              <div class="cite-card__thumb" v-if="cite.thumbnail">
                <img :src="cite.thumbnail" :alt="cite.title" />
                <span class="cite-card__play"><i class="fa-solid fa-play"></i></span>
              </div>
              <div v-else class="cite-card__code">
                <span class="cite-card__id">#{{ cite.id }}</span>
                <i class="fa-solid fa-play"></i>
              </div>

              <div class="cite-card__body">
                <div class="cite-card__meta">
                  <time>{{ cite.label || `${formatTime(cite.startSeconds)}–${formatTime(cite.endSeconds)}` }}</time>
                  <span v-if="cite.tag" class="cite-card__tag">{{ cite.tag }}</span>
                </div>
                <strong class="cite-card__title">{{ cite.title }}</strong>
              </div>
            </button>
          </div>
          <p v-else class="citation-rack__empty">等待流水线到达 Q8 引用交付阶段后生成可跳转片段卡片…</p>
        </div>

        <!-- CELL (2, 2): Grounded Markdown Answer Terminal (Locked Equal Height with Citations!) -->
        <div class="answer-terminal" :class="{ 'is-streaming': !answerReady }">
          <div class="answer-terminal__head">
            <div class="answer-terminal__title">
              <span class="status-dot" :class="{ 'is-busy': !answerReady }"></span>
              <span>GROUNDED RESPONSE // {{ activeModelLabel }}</span>
            </div>
            <span class="answer-terminal__hint">点击绿底短语直接跳转对应原片画面</span>
          </div>

          <div v-if="answerReady && displayedAnswer" class="answer-terminal__body">
            <AssistantMarkdown
              class="lab-dark-markdown"
              :content="displayedAnswer"
              :citations="markdownCitations"
              @seek="(sec) => seekVideo(sec, true)"
            />
          </div>
          <div v-else class="answer-terminal__waiting">
            <div v-if="runMode === 'replay' || liveBusy" class="pixel-loader" aria-hidden="true">
              <span></span><span></span><span></span><span></span><span></span>
            </div>
            <p>{{ liveStatus || `正在执行 ${activeStageBannerText}…` }}</p>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import http from '@/api/http'
import { chatWithStoryAi, fetchStoryLiveTrace } from '@/api/assistant'
import AssistantMarkdown from '@/components/assistant/AssistantMarkdown.vue'
import { usePlaybackAccess } from '@/composables/usePlaybackAccess'
import WorkbenchSignalGraph from './WorkbenchSignalGraph.vue'
import { ARCHITECTURE_MODULES, LAB_FILMS, PRESET_TRACES } from './thesisArchitectureData'

const emit = defineEmits(['active-module', 'inspect-blueprint-node'])

const films = LAB_FILMS
const traces = PRESET_TRACES

const runMode = ref('replay') // 'replay' | 'live'
const selectedFilmId = ref(PRESET_TRACES[0].filmId)
const activeTraceId = ref(PRESET_TRACES[0].id)

const currentFilm = computed(() => films.find((f) => f.id === selectedFilmId.value) || films[0])
const currentTrace = computed(() => traces.find((t) => t.id === activeTraceId.value) || traces[0])

// Video player & signed playback URL
const videoRef = ref(null)
const currentTime = ref(0)
const videoDuration = ref(0)
const isPlaying = ref(false)
const autoSeekVideo = ref(true)
const videoMutedForAuto = ref(true)
let pendingSeek = null

const playbackSelection = computed(() => JSON.stringify([selectedFilmId.value]))
const {
  url: playbackUrl,
  error: playbackError,
  retry: retryPlayback,
  reportError: reportPlaybackError
} = usePlaybackAccess(playbackSelection, (selection, signal) => {
  const [mediaId] = JSON.parse(selection)
  return http.post(`/media/${encodeURIComponent(mediaId)}/playback`, null, { signal })
})

const playbackDigest = computed(() => {
  const match = playbackUrl.value?.match(/\/stream\/(?:[^/]*-)?([0-9a-f]{64})(?:$|[/?#])/i)
  return match ? match[1].toLowerCase() : undefined
})

const effectiveDuration = computed(() => (
  Number.isFinite(videoDuration.value) && videoDuration.value > 0
    ? videoDuration.value
    : currentFilm.value.durationSeconds
))

const playheadPercent = computed(() => clampPercent((currentTime.value / Math.max(1, effectiveDuration.value)) * 100))

// Subtle Ambilight sampling
const ambiRgb = ref('34, 197, 94')
const ambilightVars = computed(() => ({ '--monitor-glow': ambiRgb.value }))
let ambiTimer = null
let ambiCanvas = null
let ambiCtx = null

function sampleVideoGlow() {
  const v = videoRef.value
  if (!v || v.paused || v.readyState < 2) return
  try {
    if (!ambiCanvas) {
      ambiCanvas = document.createElement('canvas')
      ambiCanvas.width = 12
      ambiCanvas.height = 8
      ambiCtx = ambiCanvas.getContext('2d', { willReadFrequently: true })
    }
    ambiCtx.drawImage(v, 0, 0, 12, 8)
    const { data } = ambiCtx.getImageData(0, 0, 12, 8)
    let r = 0, g = 0, b = 0, n = 0
    for (let i = 0; i < data.length; i += 4) {
      r += data[i]; g += data[i + 1]; b += data[i + 2]; n++
    }
    if (n) {
      ambiRgb.value = `${Math.round(r / n)}, ${Math.round(g / n)}, ${Math.round(b / n)}`
    }
  } catch {
    stopGlow()
  }
}

function startGlow() {
  stopGlow()
  ambiTimer = setInterval(sampleVideoGlow, 280)
}

function stopGlow() {
  if (ambiTimer) {
    clearInterval(ambiTimer)
    ambiTimer = null
  }
}

// Replay engine state
const currentStepIndex = ref(0)
const replayFinished = ref(false)
const isReplaying = ref(false)
const replaySpeed = ref(1)
const inspectedStepIndex = ref(0)
let replayTimer = null

// Live AI engine state (100% real telemetry from :8090 dialogue-answers, zero simulated windows)
const liveDraft = ref('')
const liveBusy = ref(false)
const liveError = ref('')
const liveElapsed = ref(0)
const liveQuestion = ref('')
const liveResult = ref(null)
const liveTrace = shallowRef(null)
const liveStageIdx = ref(-1)
const liveStageStarted = ref(0)
const firstTraceSeconds = ref(null)
const traceInterrupted = ref(false)
const lastSeekedReviewKey = ref('')
let liveTicker = null
let liveTracePoller = null
let firstTraceTimer = null
let liveController = null

const LIVE_BOOT_STEPS = [
  {
    moduleId: 'Q1',
    isLiveSkeleton: true,
    title: '影片绑定与语义意图路由',
    metric: '准备就绪',
    detail: '校验当前影片播放签名，锁定 PostgreSQL 同版本证据与关系图快照，判定模态与范围需求。',
    packet: { stage: 'Q1_intent', mode: 'live_ready' }
  },
  {
    moduleId: 'Q2',
    isLiveSkeleton: true,
    title: '帧向量与本地词项双路初筛',
    metric: '2048D + 倒排',
    detail: '编码查询向量检索高相关场景帧，并行扫描本地字幕/转写词项召回基础证据。',
    packet: { stage: 'Q2_base_hybrid', dim: 2048 }
  },
  {
    moduleId: 'Q3',
    isLiveSkeleton: true,
    title: '阀门二 · 本地图谱两跳扩展',
    metric: '两跳关联',
    detail: '通过片内人物/物品实体与关系边两跳补齐跨场关联原话。',
    packet: { stage: 'Q3_valve2_graph', max_hops: 2 }
  },
  {
    moduleId: 'Q4',
    isLiveSkeleton: true,
    title: '双槽防挤占与同场编排',
    metric: '18.5k / 22k 槽位',
    detail: '保护基础原话不被挤占，折叠连续屏显并拼入同场场景概要供说话人核对。',
    packet: { stage: 'Q4_context_pack', budget_chars: 23200 }
  },
  {
    moduleId: 'Q5',
    isLiveSkeleton: true,
    title: '阀门三 · 归属核定与回答生成',
    metric: 'GLM-5.4 推理',
    detail: '结合称呼、应答与同场概要生成结构化正文，仅在确有视觉/听觉疑点时按需请求 Q6。',
    packet: { stage: 'Q5_valve3_synthesis', model: 'glm-5-4' }
  },
  {
    moduleId: 'Q8',
    isLiveSkeleton: true,
    title: '引用绑定与播放器交付',
    metric: '#clip-C* 映射',
    detail: '将正文关键短语映射为原片绝对毫秒起点并生成缩略图片段卡。',
    packet: { stage: 'Q8_delivery' }
  }
]

function titleIsExplicitReview(c) {
  return String(c?.title || '').includes('本题已核验的原片')
}

function buildFallbackCompletedSteps(result) {
  const explicitRev = (result?.citations || []).find((c) => titleIsExplicitReview(c))
  const base = LIVE_BOOT_STEPS
  if (!explicitRev) return base
  const s = Number(explicitRev.startSeconds) || 0
  const e = Number(explicitRev.endSeconds) || s + 12
  return [
    ...base.slice(0, 4),
    base[4],
    {
      moduleId: 'Q6',
      isReviewStep: true,
      isLiveReal: true,
      seekSeconds: s,
      title: '定点原片核验 · 真实窗口音画直读',
      metric: `${formatTimePrecise(s)}–${formatTimePrecise(e)}`,
      detail: `后端已截取 [${Math.round(s * 1000)}ms, ${Math.round(e * 1000)}ms] 真实原片区间完成多模态复核。`,
      packet: { stage: 'Q6_source_review', left_ms: Math.round(s * 1000), right_ms: Math.round(e * 1000) }
    },
    base[5]
  ]
}

const displayedSteps = computed(() => {
  if (runMode.value === 'replay') return currentTrace.value.steps
  if (liveTrace.value?.found && (!liveResult.value || liveTrace.value.finished)
      && Array.isArray(liveTrace.value.steps) && liveTrace.value.steps.length) {
    const [intent, ...rest] = liveTrace.value.steps
    if (intent.moduleId !== 'Q1' || firstTraceSeconds.value == null) return liveTrace.value.steps
    const first = firstTraceSeconds.value.toFixed(2)
    return [{
      ...intent,
      firstTraceSeconds: firstTraceSeconds.value,
      detail: `发送后 ${first} 秒收到首条进度，包含片源与索引准备、服务响应和轮询等待。意图识别单独计时。${intent.detail || ''}`
    }, ...rest]
  }
  if (liveResult.value) {
    return buildFallbackCompletedSteps(liveResult.value)
  }
  return LIVE_BOOT_STEPS
})

const displayedReviewWindows = computed(() => {
  if (runMode.value === 'replay') {
    const w = currentTrace.value.reviewWindow
    if (!w) return []
    return [{
      id: 'RV1',
      key: `${w.startSeconds}-${w.endSeconds}`,
      startSeconds: w.startSeconds,
      endSeconds: w.endSeconds,
      status: (!replayFinished.value && currentTrace.value.steps[currentStepIndex.value]?.isReviewStep) ? 'running' : 'done',
      hudLabel: w.hudLabel,
      topHudCode: `Q6 SOURCE REVIEW // ${formatTimePrecise(w.startSeconds)}–${formatTimePrecise(w.endSeconds)}`,
      observation: w.observation
    }]
  }
  if (liveTrace.value?.found && Array.isArray(liveTrace.value.reviewWindows)) {
    return liveTrace.value.reviewWindows.map((w) => ({
      ...w,
      topHudCode: `Q6 SOURCE REVIEW // ${formatTimePrecise(w.startSeconds)}–${formatTimePrecise(w.endSeconds)}`
    }))
  }
  if (liveResult.value) {
    return (liveResult.value.citations || [])
      .filter((c) => titleIsExplicitReview(c))
      .map((c, idx) => {
        const s = Number(c.startSeconds) || 0
        const e = Number(c.endSeconds) || s + 12
        return {
          id: `RV${idx + 1}`,
          key: `${s}-${e}`,
          startSeconds: s,
          endSeconds: e,
          status: 'done',
          hudLabel: `Q6 已核验原片窗口 · ${formatTimePrecise(s)} – ${formatTimePrecise(e)}`,
          topHudCode: `Q6 SOURCE REVIEW // ${formatTimePrecise(s)}–${formatTimePrecise(e)}`,
          observation: '本轮在线推理已调用 Q6 截取该真实原片区间完成音画复核。'
        }
      })
  }
  return []
})

function isCitationMatchingRealReview(c) {
  if (!c) return false
  if (titleIsExplicitReview(c)) return true
  const s = Number(c.startSeconds) || 0
  const e = Number(c.endSeconds) || 0
  return displayedReviewWindows.value.some(
    (w) => Math.abs(s - w.startSeconds) <= 1.5 && Math.abs(e - w.endSeconds) <= 1.5
  )
}

const reviewLegendLabel = computed(() => {
  if (displayedReviewWindows.value.length > 0) {
    const spans = displayedReviewWindows.value
      .map((w) => `${formatTime(w.startSeconds)}–${formatTime(w.endSeconds)}`)
      .join(' · ')
    return `Q6 真实核验窗 (${spans})`
  }
  if (answerReady.value) return 'Q6 核验窗 (本轮免回看)'
  return 'Q6 按需核验窗 (未触发)'
})

const liveStageSeconds = computed(() => {
  if (runMode.value !== 'live' || !liveBusy.value || liveResult.value || liveStageIdx.value < 0) return null
  // Time observed in this stage. The server supplies the exact duration on completion.
  return Math.max(0, liveElapsed.value - liveStageStarted.value)
})

const liveStatus = computed(() => {
  if (runMode.value !== 'live' || liveResult.value) return ''
  if (liveError.value) return '请求失败，可重新提问'
  if (!liveBusy.value) return liveQuestion.value ? '已中止，可重新提问' : '等待提问'
  if (traceInterrupted.value) return '进度同步中断，正在重试…'
  if (liveStageIdx.value < 0) {
    const pending = globalThis.crypto?.randomUUID ? '等待片源与索引就绪' : '进度不可用，等待回答'
    return `${pending} · ${liveElapsed.value.toFixed(1)}s`
  }
  if (liveTrace.value?.finished) return 'Q8 · 正在接收回答…'
  const step = displayedSteps.value[liveStageIdx.value]
  if (step?.packet?.stage === 'three_valves_synthesis_started') return 'Q5 · 等待模型返回首字'
  if (step?.packet?.stage === 'three_valves_first_content') return 'Q5 · 正在生成回答'
  return ''
})

const bypassedModuleInfo = ref(null)
const showRawPacket = ref(false)

const inspectedStep = computed(() => {
  if (bypassedModuleInfo.value) return bypassedModuleInfo.value
  return displayedSteps.value[inspectedStepIndex.value] || displayedSteps.value[0]
})

const selectedGraphModuleId = computed(() => inspectedStep.value?.moduleId || 'Q1')

const activeStageBannerText = computed(() => {
  const idx = runMode.value === 'replay' ? currentStepIndex.value : liveStageIdx.value
  const step = displayedSteps.value[idx] || displayedSteps.value[0]
  return `${step.moduleId} · ${step.title}`
})

const answerReady = computed(() => (
  runMode.value === 'replay' ? replayFinished.value : Boolean(liveResult.value)
))

const displayedAnswer = computed(() => (
  runMode.value === 'replay' ? currentTrace.value.answer : (liveResult.value?.reply || '')
))

const displayedCitations = computed(() => {
  if (runMode.value === 'replay') {
    return replayFinished.value ? currentTrace.value.citations : currentTrace.value.citations.slice(0, 2)
  }
  return (liveResult.value?.citations || []).map((c, i) => {
    const isRev = isCitationMatchingRealReview(c)
    return {
      id: c.id || `C${i + 1}`,
      title: c.title || `原片片段 ${i + 1}`,
      startSeconds: Number(c.startSeconds) || 0,
      endSeconds: Number(c.endSeconds) || (Number(c.startSeconds) || 0) + 6,
      thumbnail: c.thumbnail || '',
      isReview: isRev,
      tag: isRev ? 'Q6 视觉实证' : '实时召回'
    }
  })
})

const timelinePins = computed(() => {
  const dur = Math.max(1, effectiveDuration.value)
  const raw = displayedCitations.value.map((c) => ({
    ...c,
    isReview: Boolean(c.isReview || String(c.tag || '').includes('Q6')),
    leftPct: clampPercent((c.startSeconds / dur) * 100)
  }))
  const sorted = [...raw].sort((a, b) => a.leftPct - b.leftPct)
  const lastLaneLeft = [-99, -99]
  const MIN_GAP_PCT = 4.1
  sorted.forEach((pin, idx) => {
    const closePrev = idx > 0 && Math.abs(pin.leftPct - sorted[idx - 1].leftPct) < MIN_GAP_PCT
    const closeNext = idx + 1 < sorted.length && Math.abs(sorted[idx + 1].leftPct - pin.leftPct) < MIN_GAP_PCT
    pin.hasOverlap = closePrev || closeNext || (pin.leftPct - Math.min(lastLaneLeft[0], lastLaneLeft[1]) < MIN_GAP_PCT)
    if (pin.hasOverlap) {
      const lane = lastLaneLeft[0] <= lastLaneLeft[1] ? 0 : 1
      pin.lane = lane
      pin.displayLeftPct = Math.min(98.4, Math.max(1.4, Math.max(pin.leftPct, lastLaneLeft[lane] + MIN_GAP_PCT)))
      lastLaneLeft[lane] = pin.displayLeftPct
    } else {
      pin.lane = 0
      pin.displayLeftPct = Math.min(98.4, Math.max(1.4, pin.leftPct))
      lastLaneLeft[0] = pin.displayLeftPct
    }
  })
  return sorted
})

const markdownCitations = computed(() => displayedCitations.value.map((c) => ({
  id: c.id,
  title: c.title,
  startSeconds: c.startSeconds,
  endSeconds: c.endSeconds
})))

const activeReviewBanner = computed(() => {
  const windows = displayedReviewWindows.value
  if (runMode.value === 'replay') {
    const win = windows[0]
    if (!win) return null
    const activeStep = currentTrace.value.steps[currentStepIndex.value]
    if (!replayFinished.value && activeStep?.isReviewStep) return win
    if (
      replayFinished.value &&
      currentTime.value >= win.startSeconds - 1.5 &&
      currentTime.value <= win.endSeconds + 1.5
    ) {
      return win
    }
    return null
  }
  if (liveBusy.value) {
    const runningWin = windows.find((w) => w.status === 'running')
    if (runningWin) return runningWin
    if (displayedSteps.value[liveStageIdx.value]?.moduleId === 'Q6') {
      return windows[windows.length - 1] || {
        hudLabel: 'Q6 正在定位需核验的真实原片毫秒锚点…',
        topHudCode: 'Q6 SOURCE REVIEW // LOCATING ANCHOR',
        observation: '正在根据语义线索计算原片精确切片区间并调用 ffmpeg 解码关键帧…'
      }
    }
    return null
  }
  if (liveResult.value && windows.length > 0) {
    return windows.find(
      (w) => currentTime.value >= w.startSeconds - 1.5 && currentTime.value <= w.endSeconds + 1.5
    ) || null
  }
  return null
})

function computeReviewBandStyle(win) {
  if (!win) return {}
  const dur = Math.max(1, effectiveDuration.value)
  const rawLeft = Math.min(99.6, Math.max(0, (win.startSeconds / dur) * 100))
  const rawWidth = Math.max(0.08, ((win.endSeconds - win.startSeconds) / dur) * 100)
  const width = Math.min(100 - rawLeft, rawWidth)
  return { left: `${rawLeft.toFixed(3)}%`, width: `${width.toFixed(3)}%` }
}

function computeReviewCalloutStyle(win) {
  if (!win) return {}
  const dur = Math.max(1, effectiveDuration.value)
  const midPct = (((win.startSeconds + win.endSeconds) / 2) / dur) * 100
  const clamped = Math.min(92.5, Math.max(7.5, midPct))
  return { left: `${clamped.toFixed(2)}%` }
}

const activeQuestionText = computed(() => (
  runMode.value === 'replay'
    ? currentTrace.value.question
    : (liveQuestion.value || liveDraft.value || currentFilm.value.quickQuestions[0])
))

const activeBranchLabel = computed(() => {
  if (runMode.value === 'replay') return currentTrace.value.branch
  if (liveTrace.value?.found) {
    if (liveTrace.value.hasFallback) return 'full_evidence_loop (Live 8090)'
    if (displayedReviewWindows.value.length > 0 || liveTrace.value.hasReview) {
      return 'three_valves + source_review (Live 8090)'
    }
    return 'three_valves direct (Live 8090)'
  }
  if (liveResult.value) {
    return displayedReviewWindows.value.length > 0
      ? 'three_valves + source_review (Live 8090)'
      : 'three_valves direct (Live 8090)'
  }
  return liveBusy.value ? 'three_valves routing… (Live 8090)' : '动态路由就绪 (Live 8090)'
})

const activeModelLabel = computed(() => (
  runMode.value === 'replay' ? currentTrace.value.model : (liveResult.value?.model || 'glm-5-4 + doubao-seed')
))

const displayedElapsedLabel = computed(() => {
  if (runMode.value === 'replay') return `${currentTrace.value.totalSeconds}s`
  if (liveBusy.value || liveResult.value) return `${liveElapsed.value.toFixed(2)}s`
  return '待触发'
})

function isValveModule(id) {
  return Boolean(ARCHITECTURE_MODULES[id]?.isValve)
}

function clampPercent(val) {
  if (!Number.isFinite(val)) return 0
  return Math.min(99.2, Math.max(0.4, val))
}

function formatTime(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const rem = s % 60
  if (h > 0) return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`
  return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`
}

function formatTimePrecise(sec) {
  const val = Math.max(0, Number(sec) || 0)
  const ms = Math.floor((val % 1) * 10)
  return `${formatTime(val)}.${ms}`
}

function seekVideo(seconds, playAfter = false) {
  if (seconds == null || !Number.isFinite(Number(seconds))) return
  const target = Math.max(0, Number(seconds))
  currentTime.value = target
  const video = videoRef.value
  if (!video || video.readyState < 1) {
    pendingSeek = { seconds: target, playAfter }
    return
  }
  const maxTime = Number.isFinite(video.duration) && video.duration > 1 ? video.duration - 0.3 : target
  video.currentTime = Math.min(target, maxTime)
  if (playAfter) {
    video.play().catch(() => {
      videoMutedForAuto.value = true
      video.muted = true
      video.play().catch(() => {})
    })
  }
}

function onLoadedMetadata(e) {
  const v = e.target
  videoDuration.value = v.duration || currentFilm.value.durationSeconds
  if (pendingSeek) {
    const { seconds, playAfter } = pendingSeek
    pendingSeek = null
    seekVideo(seconds, playAfter)
  } else if (runMode.value === 'replay' && currentTrace.value.anchorSeconds) {
    seekVideo(currentTrace.value.anchorSeconds, false)
  }
}

function onTimeUpdate(e) {
  currentTime.value = e.target.currentTime || 0
}

function onPlay() {
  isPlaying.value = true
  startGlow()
}

function onPause() {
  isPlaying.value = false
  stopGlow()
}

function onVolumeChange(e) {
  videoMutedForAuto.value = e.target.muted
}

function onTimelineTrackClick(e) {
  const rect = e.currentTarget.getBoundingClientRect()
  const frac = Math.min(1, Math.max(0, (e.clientX - rect.left) / Math.max(1, rect.width)))
  seekVideo(frac * effectiveDuration.value, true)
}

function clearReplayTimer() {
  if (replayTimer) {
    clearTimeout(replayTimer)
    replayTimer = null
  }
}

function syncStepSideEffects(idx) {
  bypassedModuleInfo.value = null
  const step = currentTrace.value.steps[idx]
  if (!step) return
  inspectedStepIndex.value = idx
  emit('active-module', step.moduleId)
  if (autoSeekVideo.value && step.seekSeconds != null) {
    seekVideo(step.seekSeconds, Boolean(step.isReviewStep))
  }
}

function scheduleNextReplayTick() {
  clearReplayTimer()
  if (!isReplaying.value) return
  const steps = currentTrace.value.steps
  const step = steps[currentStepIndex.value]
  if (!step) {
    isReplaying.value = false
    replayFinished.value = true
    emit('active-module', 'Q8')
    return
  }
  syncStepSideEffects(currentStepIndex.value)
  // Visual cadence: map real ms to crisp 900ms - 2200ms step duration scaled by replaySpeed
  const baseVisualMs = step.isReviewStep ? 2300 : Math.min(1650, Math.max(820, step.durationMs * 0.45 + 680))
  const delay = Math.max(280, Math.round(baseVisualMs / replaySpeed.value))
  replayTimer = setTimeout(() => {
    if (currentStepIndex.value < steps.length - 1) {
      currentStepIndex.value += 1
      scheduleNextReplayTick()
    } else {
      isReplaying.value = false
      replayFinished.value = true
      inspectedStepIndex.value = steps.length - 1
      emit('active-module', 'Q8')
    }
  }, delay)
}

function startReplayFromBeginning() {
  clearReplayTimer()
  replayFinished.value = false
  currentStepIndex.value = 0
  isReplaying.value = true
  scheduleNextReplayTick()
}

function toggleReplay() {
  if (isReplaying.value) {
    isReplaying.value = false
    clearReplayTimer()
    return
  }
  if (replayFinished.value) {
    startReplayFromBeginning()
  } else {
    isReplaying.value = true
    scheduleNextReplayTick()
  }
}

function stepForward() {
  clearReplayTimer()
  isReplaying.value = false
  const steps = currentTrace.value.steps
  if (replayFinished.value) {
    replayFinished.value = false
    currentStepIndex.value = 0
    syncStepSideEffects(0)
    return
  }
  if (currentStepIndex.value < steps.length - 1) {
    currentStepIndex.value += 1
    syncStepSideEffects(currentStepIndex.value)
  } else {
    replayFinished.value = true
    emit('active-module', 'Q8')
  }
}

function finishReplayInstantly() {
  clearReplayTimer()
  bypassedModuleInfo.value = null
  isReplaying.value = false
  replayFinished.value = true
  const lastIdx = currentTrace.value.steps.length - 1
  currentStepIndex.value = lastIdx
  inspectedStepIndex.value = lastIdx
  emit('active-module', 'Q8')
  if (autoSeekVideo.value && currentTrace.value.citations[0]) {
    seekVideo(currentTrace.value.citations[0].startSeconds, false)
  }
}

function onSelectGraphModule(modId) {
  // Find latest occurrence of modId in displayedSteps, or show bypass explanation if Q6 was skipped
  let matchedIdx = -1
  displayedSteps.value.forEach((s, idx) => {
    if (s.moduleId === modId) matchedIdx = idx
  })
  if (matchedIdx >= 0) {
    bypassedModuleInfo.value = null
    const step = displayedSteps.value[matchedIdx]
    inspectedStepIndex.value = matchedIdx
    emit('active-module', step.moduleId)
    if (step.seekSeconds != null && autoSeekVideo.value) {
      seekVideo(step.seekSeconds, false)
    }
  } else if (modId === 'Q7') {
    emit('active-module', modId)
    bypassedModuleInfo.value = {
      moduleId: 'Q7',
      title: `${ARCHITECTURE_MODULES.Q7?.name || 'Q7'}（三阀门一次收束，未触发慢思考兜底）`,
      detail: '本题在三阀门主链路（Q1→Q4→Q5/Q6）内已完成证据闭环与说话人核定，未进入 Q7 多轮补证循环。',
      packet: { stage: 'Q7_bypassed', reason: 'three_valves_converged', fallback_triggered: false }
    }
  } else {
    emit('active-module', modId)
    bypassedModuleInfo.value = {
      moduleId: modId,
      title: `${ARCHITECTURE_MODULES[modId]?.name || modId}（本轮免回看直通跳过）`,
      detail: '本题在 Q4 双槽原话与同场概要中证据已完全闭合，后端未裁剪任何原片核验窗（review=none），直接省去跨模态视频解码开销。',
      packet: { stage: `${modId}_bypassed`, reason: 'dialogue_evidence_sufficient', review_windows: [] }
    }
  }
}

function stopLivePolling() {
  clearTimeout(firstTraceTimer)
  firstTraceTimer = null
  if (liveTicker) {
    clearInterval(liveTicker)
    liveTicker = null
  }
  if (liveTracePoller) {
    clearInterval(liveTracePoller)
    liveTracePoller = null
  }
}

function setFilm(filmId) {
  cancelLiveRequest()
  selectedFilmId.value = filmId
  pendingSeek = null
  currentTime.value = 0
  videoDuration.value = 0
  liveResult.value = null
  liveTrace.value = null
  liveStageIdx.value = -1
  inspectedStepIndex.value = 0
  liveQuestion.value = ''
  lastSeekedReviewKey.value = ''
  bypassedModuleInfo.value = null
  liveError.value = ''
  liveDraft.value = currentFilm.value?.quickQuestions?.[0] || ''
}

function selectFilm(filmId) {
  if (filmId === selectedFilmId.value) return
  setFilm(filmId)
  if (runMode.value === 'replay') {
    const matching = traces.find((t) => t.filmId === filmId)
    if (matching && matching.id !== activeTraceId.value) selectTrace(matching.id, true)
  }
}

function selectTrace(traceId, autoPlay = true) {
  activeTraceId.value = traceId
  const trace = traces.find((t) => t.id === traceId)
  if (trace && trace.filmId !== selectedFilmId.value) {
    setFilm(trace.filmId)
  }
  if (autoPlay) {
    startReplayFromBeginning()
  } else {
    finishReplayInstantly()
  }
}

function switchMode(mode) {
  if (runMode.value === mode) return
  cancelLiveRequest()
  clearReplayTimer()
  isReplaying.value = false
  bypassedModuleInfo.value = null
  runMode.value = mode
  if (mode === 'replay') {
    finishReplayInstantly()
  } else {
    inspectedStepIndex.value = 0
    emit('active-module', 'Q1')
    if (!liveDraft.value) {
      liveDraft.value = currentFilm.value.quickQuestions[0] || ''
    }
  }
}

async function submitLiveQuestion(rawQuestion) {
  const content = (rawQuestion || '').trim()
  if (!content || liveBusy.value) return
  liveDraft.value = content
  liveQuestion.value = content
  liveError.value = ''
  liveResult.value = null
  liveTrace.value = null
  lastSeekedReviewKey.value = ''
  bypassedModuleInfo.value = null
  liveBusy.value = true
  liveElapsed.value = 0
  liveStageIdx.value = -1
  firstTraceSeconds.value = null
  traceInterrupted.value = false
  inspectedStepIndex.value = 0
  emit('active-module', 'Q1')

  const startedAt = performance.now()
  const controller = new AbortController()
  liveController = controller
  const mediaId = selectedFilmId.value
  const traceId = globalThis.crypto?.randomUUID?.()
  let pendingPoll = null
  stopLivePolling()

  liveTicker = setInterval(() => {
    liveElapsed.value = (performance.now() - startedAt) / 1000
  }, 100)

  const readTrace = async () => {
    try {
      const snap = await fetchStoryLiveTrace({ traceId, mediaId }, controller.signal)
      if (controller.signal.aborted) return
      traceInterrupted.value = !snap?.found && Boolean(liveTrace.value)
      if (snap?.found) {
        const changed = liveStageIdx.value !== snap.activeStepIndex
          || liveTrace.value?.activeModuleId !== snap.activeModuleId
        if (changed) liveStageStarted.value = (performance.now() - startedAt) / 1000
        if (!liveTrace.value && !liveResult.value) firstTraceSeconds.value = liveStageStarted.value
        liveTrace.value = snap
        liveStageIdx.value = snap.activeStepIndex
        if (changed && !bypassedModuleInfo.value) {
          inspectedStepIndex.value = snap.activeStepIndex
          emit('active-module', snap.activeModuleId || 'Q1')
        }

        const targetWin = snap.reviewWindows?.find((w) => w.status === 'running')
          || snap.reviewWindows?.[snap.reviewWindows.length - 1]
        if (targetWin && targetWin.key !== lastSeekedReviewKey.value) {
          lastSeekedReviewKey.value = targetWin.key
          if (autoSeekVideo.value) {
            seekVideo(targetWin.startSeconds, true)
          }
        }
      }
    } catch {
      if (!controller.signal.aborted) traceInterrupted.value = true
    }
  }

  const pollLiveTrace = () => {
    if (!pendingPoll) pendingPoll = readTrace().finally(() => { pendingPoll = null })
    return pendingPoll
  }

  if (traceId) {
    firstTraceTimer = setTimeout(pollLiveTrace, 120)
    // One request at a time, within the live-trace endpoint's 180/minute limit.
    liveTracePoller = setInterval(pollLiveTrace, 450)
  }

  try {
    const payload = {
      mediaId,
      traceId,
      playbackDigest: playbackDigest.value,
      anchorSeconds: Math.floor(currentTime.value || 0),
      messages: [{ role: 'user', content }]
    }
    const data = await chatWithStoryAi(payload, controller.signal)
    if (controller.signal.aborted) return
    liveElapsed.value = (performance.now() - startedAt) / 1000
    liveResult.value = data
    stopLivePolling()
    await pendingPoll
    if (controller.signal.aborted) return
    if (traceId && !liveTrace.value?.finished) await pollLiveTrace()
    if (controller.signal.aborted) return
    bypassedModuleInfo.value = null
    const finalSteps = displayedSteps.value
    liveStageIdx.value = finalSteps.length - 1
    const q6StepIdx = finalSteps.findIndex((s) => s.moduleId === 'Q6')
    inspectedStepIndex.value = q6StepIdx >= 0 ? q6StepIdx : finalSteps.length - 1
    emit('active-module', q6StepIdx >= 0 ? 'Q6' : 'Q8')
    if (autoSeekVideo.value) {
      if (displayedReviewWindows.value.length > 0) {
        seekVideo(displayedReviewWindows.value[0].startSeconds, true)
      } else if (data?.citations?.length) {
        seekVideo(data.citations[0].startSeconds, true)
      }
    }
  } catch (err) {
    if (controller.signal.aborted || err?.code === 'ERR_CANCELED' || err?.name === 'CanceledError') return
    const status = err?.response?.status
    if (status === 401 || status === 403) {
      liveError.value = '在线实时问答需登录账号或刷新播放会话；你可直接切换至「实测轨迹动态回放」零等待演示全部真实轨迹。'
    } else {
      liveError.value = err?.response?.data?.message || '在线推理请求超时或服务繁忙，可先使用「实测轨迹动态回放」稳定演示。'
    }
  } finally {
    if (liveController === controller) cancelLiveRequest()
  }
}

function cancelLiveRequest() {
  liveController?.abort()
  liveController = null
  stopLivePolling()
  liveBusy.value = false
  if (!liveResult.value) {
    liveTrace.value = null
    liveStageIdx.value = -1
    inspectedStepIndex.value = 0
    bypassedModuleInfo.value = null
  }
}

watch(playbackUrl, () => {
  stopGlow()
  isPlaying.value = false
})

onMounted(() => {
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduce) {
    finishReplayInstantly()
  } else {
    startReplayFromBeginning()
  }
})

onBeforeUnmount(() => {
  clearReplayTimer()
  cancelLiveRequest()
  stopGlow()
})
</script>

<style scoped>
.wb-section {
  scroll-margin-top: 78px;
  padding: 44px 24px 54px;
  background: #0e1014;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.wb-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  flex-wrap: wrap;
  margin-bottom: 22px;
}

.wb-eyebrow {
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0.14em;
  color: #8cf5c0;
  margin-bottom: 8px;
}

.wb-head h2 {
  font-family: var(--font-display);
  font-size: clamp(22px, 2.2vw, 30px);
  font-weight: 650;
  color: #f6f5f1;
  margin-bottom: 8px;
}

.wb-lead {
  font-size: 13.5px;
  line-height: 1.65;
  color: rgba(244, 242, 238, 0.64);
  max-width: 72ch;
}

.wb-lead code {
  font-family: var(--font-mono);
  font-size: 12px;
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(140, 245, 192, 0.12);
  color: #8cf5c0;
}

.wb-mode-switch {
  display: inline-flex;
  padding: 4px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: #14171d;
  gap: 4px;
}

.wb-mode-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 34px;
  padding: 0 14px;
  border-radius: 6px;
  border: 1px solid transparent;
  background: transparent;
  color: rgba(244, 242, 238, 0.64);
  font-family: var(--font-mono);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.18s ease;
}

.wb-mode-btn:hover {
  color: #ffffff;
}

.wb-mode-btn.is-active {
  background: rgba(34, 197, 94, 0.16);
  border-color: rgba(74, 222, 128, 0.45);
  color: #d8fce8;
}

/* Film Switcher */
.wb-film-bar {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 16px;
}

.film-chip {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 9px 12px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.09);
  background: #14171d;
  color: #f4f2ee;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.18s ease, background 0.18s ease, transform 0.18s ease;
}

.film-chip:hover {
  border-color: rgba(255, 255, 255, 0.24);
  background: #191d25;
}

.film-chip.is-active {
  border-color: rgba(74, 222, 128, 0.55);
  background: linear-gradient(135deg, rgba(20, 45, 31, 0.6), #161a21);
}

.film-chip__poster {
  width: 38px;
  height: 50px;
  object-fit: cover;
  border-radius: 5px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  flex-shrink: 0;
}

.film-chip__meta {
  min-width: 0;
  flex: 1;
}

.film-chip__title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
}

.film-chip__title-row strong {
  font-size: 13.5px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.film-chip__quality {
  font-family: var(--font-mono);
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 4px;
  border: 1px solid rgba(140, 245, 192, 0.32);
  color: #8cf5c0;
  flex-shrink: 0;
}

.film-chip__stats {
  display: flex;
  align-items: center;
  gap: 6px;
  font-family: var(--font-mono);
  font-size: 11px;
  color: rgba(244, 242, 238, 0.55);
}

/* Preset Deck */
.wb-control-deck {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 20px;
}

.preset-list {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 8px;
}

.preset-card {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 6px;
  padding: 11px 12px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.09);
  background: #13161c;
  color: rgba(244, 242, 238, 0.85);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.18s ease, background 0.18s ease, transform 0.18s ease;
}

.preset-card:hover {
  border-color: rgba(255, 255, 255, 0.25);
  transform: translateY(-1px);
}

.preset-card.is-active {
  border-color: rgba(74, 222, 128, 0.55);
  background: linear-gradient(160deg, rgba(22, 52, 36, 0.55), #151920);
  box-shadow: inset 0 0 0 1px rgba(140, 245, 192, 0.15);
}

.preset-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  flex-wrap: wrap;
}

.preset-badge {
  font-family: var(--font-mono);
  font-size: 9.5px;
  padding: 1px 5px;
  border-radius: 3px;
  background: rgba(56, 189, 248, 0.14);
  color: #7dd3fc;
}

.preset-speedup {
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: #8cf5c0;
}

.preset-card__q {
  font-size: 12.5px;
  font-weight: 600;
  line-height: 1.38;
  color: #f6f5f1;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.preset-card__sub {
  font-size: 10.5px;
  line-height: 1.35;
  color: rgba(244, 242, 238, 0.5);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.replay-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 10px 14px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.09);
  background: #13161c;
}

.replay-toolbar__left,
.replay-toolbar__right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.ctrl-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 32px;
  padding: 0 13px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: #1b1f27;
  color: #f4f2ee;
  font-family: var(--font-mono);
  font-size: 11.5px;
  cursor: pointer;
  transition: all 0.16s ease;
}

.ctrl-btn:hover:not(:disabled) {
  border-color: rgba(255, 255, 255, 0.34);
  background: #232832;
}

.ctrl-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.ctrl-btn--primary {
  background: rgba(34, 197, 94, 0.2);
  border-color: rgba(74, 222, 128, 0.52);
  color: #dcffe8;
}

.ctrl-btn--primary:hover:not(:disabled) {
  background: rgba(34, 197, 94, 0.3);
  border-color: #4ade80;
}

.ctrl-btn--danger {
  background: rgba(239, 68, 68, 0.2);
  border-color: rgba(248, 113, 113, 0.5);
  color: #fecaca;
}

.speed-seg {
  display: inline-flex;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  overflow: hidden;
}

.speed-btn {
  height: 28px;
  padding: 0 9px;
  border: 0;
  background: #171a21;
  color: rgba(244, 242, 238, 0.6);
  font-family: var(--font-mono);
  font-size: 11px;
  cursor: pointer;
}

.speed-btn.is-active {
  background: rgba(140, 245, 192, 0.18);
  color: #8cf5c0;
}

.autoseek-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: rgba(244, 242, 238, 0.72);
  cursor: pointer;
}

/* Live Mode Input */
.wb-live-deck {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  border-radius: 9px;
  border: 1px solid rgba(74, 222, 128, 0.28);
  background: #13171d;
  margin-bottom: 20px;
}

.live-quick-row {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}

.live-quick-label {
  font-family: var(--font-mono);
  font-size: 11px;
  color: rgba(244, 242, 238, 0.55);
}

.quick-q-pill {
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  background: #1a1f27;
  color: rgba(244, 242, 238, 0.84);
  font-size: 12px;
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease;
}

.quick-q-pill:hover:not(:disabled) {
  border-color: rgba(140, 245, 192, 0.5);
  color: #ffffff;
}

.live-form {
  display: flex;
  gap: 10px;
  align-items: center;
}

.live-input-wrap {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 10px;
  height: 38px;
  padding: 0 12px;
  border-radius: 7px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: #0d0f13;
}

.live-prompt-prefix {
  font-family: var(--font-mono);
  font-size: 11px;
  color: #8cf5c0;
  white-space: nowrap;
}

.live-input {
  flex: 1;
  border: 0;
  outline: none;
  background: transparent;
  color: #f6f5f1;
  font-size: 13px;
}

.live-error-banner {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 6px;
  border: 1px solid rgba(245, 158, 11, 0.4);
  background: rgba(56, 36, 10, 0.45);
  color: #fde68a;
  font-size: 12px;
}

/* Strict 2x2 Equal-Height Bento Grid */
.wb-main-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.04fr) minmax(0, 1fr);
  gap: 16px;
  align-items: stretch;
}

.monitor-frame {
  display: flex;
  flex-direction: column;
  height: 100%;
  border-radius: 11px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: #12151b;
  overflow: hidden;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.48), 0 0 48px rgba(var(--monitor-glow), 0.1);
  transition: border-color 0.25s ease, box-shadow 0.35s ease;
}

.pipe-console-card {
  display: flex;
  flex-direction: column;
  height: 100%;
  border-radius: 11px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: #12151b;
  overflow: hidden;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.42);
}

.monitor-frame.is-reviewing {
  border-color: rgba(245, 158, 11, 0.7);
  box-shadow: 0 20px 52px rgba(0, 0, 0, 0.55), 0 0 42px rgba(245, 158, 11, 0.22);
}

.monitor-hud-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 12px;
  background: #0b0d11;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  font-family: var(--font-mono);
  font-size: 10.5px;
}

.monitor-hud-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.rec-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #22c55e;
  box-shadow: 0 0 8px #22c55e;
  flex-shrink: 0;
}

.rec-dot.is-amber {
  background: #f59e0b;
  box-shadow: 0 0 10px #f59e0b;
}

.hud-code {
  color: #d8fce8;
  letter-spacing: 0.06em;
}

.monitor-frame.is-reviewing .hud-code {
  color: #fde68a;
}

.hud-sha {
  color: rgba(244, 242, 238, 0.42);
}

.hud-timecode {
  color: #8cf5c0;
  font-variant-numeric: tabular-nums;
}

.monitor-screen {
  position: relative;
  flex: 1;
  aspect-ratio: 16 / 9;
  background: #050608;
}

.monitor-screen video {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: contain;
  background: #000000;
}

.monitor-placeholder {
  position: relative;
  width: 100%;
  height: 100%;
}

.monitor-placeholder img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  opacity: 0.35;
}

.monitor-placeholder__overlay {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
}

.review-reticle {
  position: absolute;
  inset: 10px 10px 48px;
  pointer-events: none;
  display: flex;
  align-items: flex-start;
  justify-content: flex-start;
}

.review-reticle__corners {
  position: absolute;
  inset: 0;
  border: 1px dashed rgba(251, 191, 36, 0.65);
  border-radius: 6px;
  box-shadow: inset 0 0 28px rgba(245, 158, 11, 0.16);
}

.review-reticle__badge {
  position: relative;
  z-index: 2;
  max-width: 88%;
  margin: 10px;
  padding: 9px 12px;
  border-radius: 7px;
  border: 1px solid rgba(251, 191, 36, 0.55);
  background: rgba(20, 14, 6, 0.88);
  color: #fef3c7;
}

.review-tag {
  display: inline-block;
  font-family: var(--font-mono);
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 3px;
  background: rgba(245, 158, 11, 0.28);
  color: #fde68a;
  margin-bottom: 4px;
}

.review-reticle__badge strong {
  display: block;
  font-family: var(--font-mono);
  font-size: 11.5px;
  margin-bottom: 3px;
}

.review-reticle__badge p {
  font-size: 11.5px;
  line-height: 1.45;
  color: rgba(254, 243, 199, 0.86);
}

/* Evidence Timeline */
.evidence-timeline {
  margin-top: auto;
  padding: 10px 12px 13px;
  background: #0f1217;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

.evidence-timeline__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  font-family: var(--font-mono);
  font-size: 10px;
  color: rgba(244, 242, 238, 0.52);
  margin-bottom: 14px;
}

.evidence-timeline__legend {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.lg-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 2px;
  margin-right: 4px;
}

.lg-dot--cite { background: #22c55e; }
.lg-dot--review { background: #f59e0b; }

.evidence-timeline__track {
  position: relative;
  height: 34px;
  border-radius: 5px;
  background: #191d25;
  border: 1px solid rgba(255, 255, 255, 0.09);
  cursor: pointer;
}

.evidence-timeline__playhead {
  position: absolute;
  top: -2px;
  bottom: -2px;
  width: 2px;
  background: #ffffff;
  box-shadow: 0 0 8px #ffffff;
  pointer-events: none;
  z-index: 5;
}

.evidence-timeline__review-band {
  position: absolute;
  top: 1px;
  bottom: 1px;
  min-width: 4px;
  border-radius: 2px;
  background: rgba(245, 158, 11, 0.42);
  border: 1px solid #fbbf24;
  box-shadow: 0 0 12px rgba(245, 158, 11, 0.45);
  z-index: 2;
  cursor: pointer;
}

.evidence-timeline__review-band.is-running {
  background: rgba(251, 191, 36, 0.62);
  box-shadow: 0 0 18px rgba(251, 191, 36, 0.78);
  animation: q6Pulse 1.1s infinite ease-in-out;
}

.evidence-timeline__review-callout {
  position: absolute;
  top: -13px;
  transform: translateX(-50%);
  padding: 0 6px;
  height: 14px;
  line-height: 12px;
  border-radius: 3px;
  border: 1px solid rgba(254, 243, 199, 0.65);
  background: #f59e0b;
  color: #160e02;
  font-family: var(--font-mono);
  font-size: 8.5px;
  font-weight: 700;
  letter-spacing: 0.02em;
  white-space: nowrap;
  z-index: 6;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.55);
  transition: transform 0.14s ease, background 0.14s ease;
}

.evidence-timeline__review-callout:hover {
  background: #fde68a;
  transform: translateX(-50%) translateY(-1px);
}

.evidence-timeline__review-callout.is-running {
  background: #fde047;
  box-shadow: 0 0 12px rgba(250, 204, 21, 0.75);
}

@keyframes q6Pulse {
  0%, 100% { opacity: 0.78; }
  50% { opacity: 1; }
}

.evidence-timeline__pin {
  position: absolute;
  top: 50%;
  transform: translate(-50%, -50%);
  height: 15px;
  padding: 0 4px;
  border-radius: 3px;
  border: 1px solid rgba(74, 222, 128, 0.65);
  background: rgba(16, 48, 30, 0.92);
  color: #bbf7d0;
  font-family: var(--font-mono);
  font-size: 9px;
  z-index: 2;
  cursor: pointer;
  transition: transform 0.14s ease, background 0.14s ease;
}

.evidence-timeline__pin.is-lane-top {
  top: 28%;
}

.evidence-timeline__pin.is-lane-bot {
  top: 72%;
}

.evidence-timeline__pin.is-review-pin {
  border-color: rgba(251, 191, 36, 0.9);
  background: rgba(68, 42, 8, 0.94);
  color: #fde68a;
  z-index: 3;
}

.evidence-timeline__pin.is-near,
.evidence-timeline__pin:hover {
  background: #22c55e;
  color: #06140b;
  font-weight: 700;
  z-index: 4;
}

.evidence-timeline__pin.is-review-pin.is-near,
.evidence-timeline__pin.is-review-pin:hover {
  background: #fbbf24;
  color: #1c1204;
}

/* Citation Cards (Row 2 Left — Locked Equal Height with Answer Terminal!) */
.citation-rack {
  display: flex;
  flex-direction: column;
  height: 332px;
  padding: 12px 14px;
  border-radius: 11px;
  border: 1px solid rgba(255, 255, 255, 0.11);
  background: #12151b;
  overflow: hidden;
}

.citation-rack__head {
  display: flex;
  justify-content: space-between;
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: rgba(244, 242, 238, 0.56);
  margin-bottom: 10px;
  flex-shrink: 0;
}

.citation-rack__grid {
  flex: 1;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-content: start;
  gap: 8px;
  overflow-y: auto;
}

.cite-card:last-child:nth-child(odd) {
  grid-column: 1 / -1;
}

.cite-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 7px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: #171b23;
  color: #f4f2ee;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.16s ease, background 0.16s ease;
}

.cite-card:hover,
.cite-card.is-active {
  border-color: rgba(74, 222, 128, 0.55);
  background: rgba(22, 48, 34, 0.5);
}

.cite-card__thumb {
  position: relative;
  width: 56px;
  height: 36px;
  border-radius: 4px;
  overflow: hidden;
  flex-shrink: 0;
}

.cite-card__thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.cite-card__play {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, 0.38);
  font-size: 10px;
}

.cite-card__code {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 36px;
  border-radius: 5px;
  border: 1px solid rgba(140, 245, 192, 0.28);
  background: rgba(16, 40, 28, 0.55);
  color: #8cf5c0;
  font-family: var(--font-mono);
  font-size: 10px;
  gap: 2px;
  flex-shrink: 0;
}

.cite-card__body {
  min-width: 0;
  flex: 1;
}

.cite-card__meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-family: var(--font-mono);
  font-size: 10px;
  color: #8cf5c0;
  margin-bottom: 2px;
}

.cite-card__tag {
  padding: 0 4px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.07);
  color: rgba(244, 242, 238, 0.68);
  font-size: 9.5px;
}

.cite-card__title {
  display: block;
  font-size: 11.5px;
  font-weight: 500;
  line-height: 1.35;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.citation-rack__empty {
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: rgba(244, 242, 238, 0.45);
  padding: 8px 0;
}

/* Pipeline Right Column */
.pipe-summary-bar {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 11px 14px;
  background: #13171e;
}

.pipe-summary-bar__question {
  display: flex;
  align-items: center;
  gap: 9px;
}

.q-badge {
  font-family: var(--font-mono);
  font-size: 10px;
  padding: 2px 7px;
  border-radius: 4px;
  background: rgba(34, 197, 94, 0.18);
  color: #8cf5c0;
  flex-shrink: 0;
}

.pipe-summary-bar__question strong {
  font-size: 14px;
  color: #ffffff;
}

.pipe-summary-bar__metrics {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) repeat(2, minmax(0, 0.75fr));
  gap: 8px;
}

.mini-stat {
  padding: 6px 9px;
  border-radius: 6px;
  background: #0d1015;
  border: 1px solid rgba(255, 255, 255, 0.06);
}

.mini-stat span {
  display: block;
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: rgba(244, 242, 238, 0.48);
  margin-bottom: 2px;
}

.mini-stat strong {
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: rgba(244, 242, 238, 0.9);
}

.mini-stat--accent strong {
  color: #4ade80;
  font-size: 13px;
}

.strike-muted {
  text-decoration: line-through;
  color: rgba(248, 113, 113, 0.75) !important;
}

/* Step Cards */
.pipe-steps {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.pipe-step {
  display: flex;
  gap: 10px;
  cursor: pointer;
}

.pipe-step__rail {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 34px;
  flex-shrink: 0;
}

.pipe-step__node {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 26px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: #141820;
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 650;
  color: rgba(244, 242, 238, 0.55);
  transition: all 0.2s ease;
}

.pipe-step__wire {
  flex: 1;
  width: 2px;
  min-height: 10px;
  background: rgba(255, 255, 255, 0.08);
  margin: 3px 0;
}

.pipe-step--done .pipe-step__node {
  border-color: rgba(74, 222, 128, 0.5);
  background: rgba(20, 50, 34, 0.72);
  color: #bbf7d0;
}

.pipe-step--done .pipe-step__wire {
  background: rgba(74, 222, 128, 0.45);
}

.pipe-step--active .pipe-step__node {
  border-color: #4ade80;
  background: #22c55e;
  color: #05160c;
  box-shadow: 0 0 14px rgba(34, 197, 94, 0.65);
}

.pipe-step.is-review-node.pipe-step--done .pipe-step__node,
.pipe-step.is-review-node.pipe-step--active .pipe-step__node {
  border-color: #fbbf24;
  background: rgba(245, 158, 11, 0.28);
  color: #fef3c7;
  box-shadow: 0 0 14px rgba(245, 158, 11, 0.42);
}

.pipe-step__card {
  flex: 1;
  min-width: 0;
  padding: 9px 12px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: #13161d;
  transition: border-color 0.18s ease, background 0.18s ease;
}

.pipe-step:hover .pipe-step__card,
.pipe-step.is-selected .pipe-step__card {
  border-color: rgba(140, 245, 192, 0.42);
  background: #171c25;
}

.pipe-step--active .pipe-step__card {
  border-color: rgba(74, 222, 128, 0.65);
  background: linear-gradient(90deg, rgba(22, 54, 36, 0.45), #161b23);
}

.pipe-step.is-review-node.pipe-step--active .pipe-step__card {
  border-color: rgba(251, 191, 36, 0.7);
  background: linear-gradient(90deg, rgba(64, 40, 10, 0.5), #18171c);
}

.pipe-step__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 4px;
}

.pipe-step__title-group {
  display: flex;
  align-items: center;
  gap: 7px;
}

.valve-pill {
  font-family: var(--font-mono);
  font-size: 9.5px;
  padding: 1px 6px;
  border-radius: 3px;
  background: rgba(34, 197, 94, 0.2);
  border: 1px solid rgba(74, 222, 128, 0.4);
  color: #8cf5c0;
}

.pipe-step__title-group h4 {
  font-size: 13px;
  font-weight: 600;
  color: #f4f2ee;
}

.pipe-step__right {
  display: flex;
  align-items: center;
  gap: 8px;
  font-family: var(--font-mono);
  font-size: 10.5px;
}

.step-metric {
  color: rgba(244, 242, 238, 0.68);
}

.step-status-badge {
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.06);
  color: rgba(244, 242, 238, 0.5);
  font-size: 9.5px;
}

.pipe-step--done .step-status-badge {
  background: rgba(34, 197, 94, 0.14);
  color: #86efac;
}

.pipe-step--active .step-status-badge {
  background: rgba(34, 197, 94, 0.28);
  color: #ffffff;
}

.pipe-step__desc {
  font-size: 12px;
  line-height: 1.5;
  color: rgba(244, 242, 238, 0.64);
}

/* Packet Inspector (Pinned Bottom Strip inside Pipe Console Card) */
.packet-inspector {
  background: #0d1015;
  overflow: hidden;
  flex-shrink: 0;
}

.packet-inspector__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 14px;
  background: #12161e;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: #8cf5c0;
}

.packet-inspector__title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.packet-inspector__actions {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.json-toggle-btn {
  height: 21px;
  padding: 0 7px;
  border-radius: 4px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: #181c24;
  color: rgba(244, 242, 238, 0.78);
  font-family: var(--font-mono);
  font-size: 9.5px;
  cursor: pointer;
}

.json-toggle-btn:hover {
  border-color: #8cf5c0;
  color: #ffffff;
}

.blueprint-jump-btn {
  border: 0;
  background: transparent;
  color: #7dd3fc;
  font-family: var(--font-mono);
  font-size: 10.5px;
  cursor: pointer;
}

.blueprint-jump-btn:hover {
  text-decoration: underline;
}

.packet-inspector__desc {
  padding: 8px 14px 10px;
  font-size: 12px;
  line-height: 1.48;
  color: rgba(244, 242, 238, 0.78);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.packet-inspector__code {
  margin: 0;
  padding: 0 14px 10px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  line-height: 1.45;
  color: #d6e4f0;
  max-height: 92px;
  overflow: auto;
}

/* Grounded Answer Terminal (Row 2 Right — Locked Equal Height with Citation Rack!) */
.answer-terminal {
  display: flex;
  flex-direction: column;
  height: 332px;
  border-radius: 11px;
  border: 1px solid rgba(74, 222, 128, 0.28);
  background: #12161d;
  overflow: hidden;
}

.answer-terminal__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 14px;
  background: rgba(18, 38, 28, 0.45);
  border-bottom: 1px solid rgba(74, 222, 128, 0.18);
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: #bbf7d0;
  flex-shrink: 0;
}

.answer-terminal__title {
  display: flex;
  align-items: center;
  gap: 8px;
}

.status-dot.is-busy {
  background: #f59e0b;
  box-shadow: 0 0 10px #f59e0b;
}

.answer-terminal__hint {
  color: rgba(140, 245, 192, 0.68);
}

.answer-terminal__body {
  flex: 1;
  padding: 14px 16px;
  overflow-y: auto;
}

.lab-dark-markdown {
  color: rgba(244, 242, 238, 0.9);
  font-size: 13.5px;
  line-height: 1.72;
}

.lab-dark-markdown :deep(.assistant-markdown__clip) {
  border-color: rgba(74, 222, 128, 0.48);
  background: rgba(34, 197, 94, 0.16);
  color: #8cf5c0;
  padding: 1px 7px;
  border-radius: 4px;
}

.lab-dark-markdown :deep(.assistant-markdown__clip:hover) {
  background: rgba(34, 197, 94, 0.32);
  color: #ffffff;
}

.answer-terminal__waiting {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 20px 16px;
  font-family: var(--font-mono);
  font-size: 12px;
  color: rgba(244, 242, 238, 0.72);
}

.pixel-loader {
  display: inline-flex;
  gap: 4px;
}

.pixel-loader span {
  width: 6px;
  height: 6px;
  background: #4ade80;
  animation: pxPulse 0.9s infinite ease-in-out;
}

.pixel-loader span:nth-child(2) { animation-delay: 0.12s; }
.pixel-loader span:nth-child(3) { animation-delay: 0.24s; }
.pixel-loader span:nth-child(4) { animation-delay: 0.36s; }
.pixel-loader span:nth-child(5) { animation-delay: 0.48s; }

@keyframes pxPulse {
  0%, 100% { opacity: 0.25; transform: scale(0.85); }
  50% { opacity: 1; transform: scale(1.2); }
}

.hud-fade-enter-active,
.hud-fade-leave-active {
  transition: opacity 0.22s ease, transform 0.22s ease;
}

.hud-fade-enter-from,
.hud-fade-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

@media (max-width: 1200px) {
  .preset-list {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .wb-main-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 760px) {
  .wb-section {
    padding: 32px 16px 40px;
  }
  .wb-film-bar,
  .preset-list,
  .citation-rack__grid,
  .pipe-summary-bar__metrics {
    grid-template-columns: 1fr;
  }
  .live-form {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
