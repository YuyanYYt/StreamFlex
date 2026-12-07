<template>
  <section id="lab-stage-analytics" class="an-section" aria-labelledby="an-heading">
    <div class="sec-wrap">
      <div class="an-head">
        <div>
          <p class="an-eyebrow">03 // QUANTITATIVE STAGE EFFECTIVENESS &amp; COMPONENT ABLATION</p>
          <h2 id="an-heading">各阶段量化指标 · 建库画像、链路耗时解剖与模块消融实验</h2>
          <p class="an-lead">
            围绕本系统离线建库（<code>A1–A5</code>）与在线三阀门闭环（<code>Q1–Q8</code>）自身的四项核心工程指标展开：多粒度证据金字塔规模、单题各环节毫秒占比、双槽与同场机制逐步消融，以及
            <code>0.44</code> 向量入图门禁标定。
          </p>
        </div>
      </div>

      <div class="an-bento">
        <!-- METRIC 01: Offline Pipeline (A1-A5) Multimodal Corpus & Vector Storage Profile -->
        <article class="an-card">
          <div class="an-card__top">
            <div>
              <span class="an-tag">METRIC 01 // OFFLINE INDEXING PROFILE (A1–A5)</span>
              <h3>已建库影片多粒度证据规模与原帧向量精简率</h3>
            </div>
            <span class="an-kpi-pill">A5 向量精简 {{ activeCorpus.vectorReduction }}</span>
          </div>

          <div class="case-tabs" role="tablist" aria-label="选择已建库影片">
            <button
              v-for="item in data.corpusProfiles"
              :key="item.id"
              type="button"
              role="tab"
              class="case-tab"
              :class="{ 'is-active': selectedCorpusId === item.id }"
              :aria-selected="selectedCorpusId === item.id"
              @click="selectedCorpusId = item.id"
            >
              {{ item.film }} · {{ item.spec }}
            </button>
          </div>

          <div class="corpus-stats-grid">
            <div class="corpus-stat">
              <span>A3 原画帧 (2048D)</span>
              <strong>{{ activeCorpus.frames2048d.toLocaleString() }}</strong>
            </div>
            <div class="corpus-stat">
              <span>A2 对齐原话行</span>
              <strong>{{ activeCorpus.alignedDialogues.toLocaleString() }}</strong>
            </div>
            <div class="corpus-stat">
              <span>A3 结构化事件</span>
              <strong>{{ activeCorpus.narrativeEvents.toLocaleString() }}</strong>
            </div>
            <div class="corpus-stat">
              <span>A4 图谱实体 / 关系边</span>
              <strong>{{ activeCorpus.graphEntities }} / {{ activeCorpus.graphEdges }}</strong>
            </div>
          </div>

          <div class="latency-bars">
            <div v-for="bar in corpusBars" :key="bar.label" class="lat-row">
              <div class="lat-row__head">
                <span class="lat-row__name">{{ bar.label }}</span>
                <strong class="lat-row__val" :style="{ color: bar.color }">{{ bar.display }}</strong>
              </div>
              <div class="lat-track">
                <div class="lat-fill" :style="{ width: `${bar.pct}%`, background: bar.gradient }"></div>
              </div>
            </div>
          </div>

          <div class="an-insight-box">
            <span class="insight-badge">A4 均值池化 + A5 原子事务</span>
            <p>{{ activeCorpus.highlight }}</p>
          </div>
        </article>

        <!-- METRIC 02: Online Per-Stage Latency Waterfall (Q1-Q8) -->
        <article class="an-card">
          <div class="an-card__top">
            <div>
              <span class="an-tag">METRIC 02 // ONLINE STAGE BREAKDOWN (Q1–Q8)</span>
              <h3>单次在线问答各环节耗时分布剖析</h3>
            </div>
            <div class="waterfall-switch">
              <button
                type="button"
                class="wf-btn"
                :class="{ 'is-active': waterfallKey === 'direct' }"
                @click="waterfallKey = 'direct'"
              >
                免回看直通 (85%)
              </button>
              <button
                type="button"
                class="wf-btn"
                :class="{ 'is-active': waterfallKey === 'review' }"
                @click="waterfallKey = 'review'"
              >
                Q6 原片核验 (15%)
              </button>
            </div>
          </div>

          <p class="wf-sub">{{ activeWaterfall.label }}</p>

          <div class="wf-stacked-bar" aria-label="阶段耗时比例条">
            <div
              v-for="seg in activeWaterfall.stages.filter((s) => s.seconds > 0)"
              :key="seg.code"
              class="wf-seg"
              :style="{
                width: `${Math.max(2.2, (seg.seconds / activeWaterfall.totalSeconds) * 100)}%`,
                background: seg.color
              }"
              :title="`${seg.code} ${seg.name}: ${seg.seconds}s`"
            ></div>
          </div>

          <div class="wf-list">
            <div v-for="st in activeWaterfall.stages" :key="st.code" class="wf-row">
              <span class="wf-code" :style="{ borderColor: st.color, color: st.color }">{{ st.code }}</span>
              <div class="wf-main">
                <div class="wf-main__top">
                  <span>{{ st.name }}</span>
                  <strong>{{ st.seconds.toFixed(2) }}s <small>({{ ((st.seconds / activeWaterfall.totalSeconds) * 100).toFixed(1) }}%)</small></strong>
                </div>
                <div class="wf-mini-track">
                  <div
                    class="wf-mini-fill"
                    :style="{
                      width: `${st.seconds === 0 ? 0 : Math.max(2, (st.seconds / activeWaterfall.totalSeconds) * 100)}%`,
                      background: st.color
                    }"
                  ></div>
                </div>
              </div>
              <span class="wf-note">{{ st.note }}</span>
            </div>
          </div>

          <div class="an-insight-box">
            <span class="insight-badge">本地检索+图谱仅占 {{ retrievalSharePercent }}%</span>
            <p>
              <code>Q2 双路初筛 + Q3 两跳图谱 + Q4 双槽编排</code> 合计仅耗时
              <strong>{{ retrievalTotalSeconds }}s</strong>；常规问题免视频解码直达阀门三流式输出（首字响应 2.28s），仅在关键视觉歧义时按需启动 <code>Q6</code> 12 秒靶向核验。
            </p>
          </div>
        </article>

        <!-- METRIC 03: Component-by-Component Ablation Matrix -->
        <article class="an-card">
          <div class="an-card__top">
            <div>
              <span class="an-tag">METRIC 03 // MODULE ABLATION (Q2 → Q5)</span>
              <h3>图谱扩展、双槽保底与同场说话人机制消融实验</h3>
            </div>
            <span class="an-kpi-pill an-kpi-pill--amber">20 / 20 地标闭合</span>
          </div>

          <div class="ablation-list">
            <div
              v-for="row in data.ablationSteps"
              :key="row.version"
              class="ab-card"
              :class="`ab-card--${row.verdict}`"
            >
              <div class="ab-card__head">
                <div>
                  <strong>{{ row.version }}</strong>
                  <span class="ab-tag">{{ row.tag }}</span>
                </div>
                <div class="ab-scores">
                  <span class="ab-score">关键地标 <b>{{ row.landmarksHit }}</b></span>
                  <span class="ab-score">说话人归属 <b>{{ row.speakerAccuracy }}%</b></span>
                </div>
              </div>

              <div class="ab-dual-bars">
                <div class="ab-bar-group">
                  <span>证据地标覆盖</span>
                  <div class="ab-track">
                    <div class="ab-fill ab-fill--recall" :style="{ width: `${row.landmarkRecall}%` }"></div>
                  </div>
                  <em>{{ row.landmarkRecall }}%</em>
                </div>
                <div class="ab-bar-group">
                  <span>群戏归属准确</span>
                  <div class="ab-track">
                    <div class="ab-fill ab-fill--speaker" :style="{ width: `${row.speakerAccuracy}%` }"></div>
                  </div>
                  <em>{{ row.speakerAccuracy }}%</em>
                </div>
              </div>

              <div class="ab-foot">
                <span class="ab-ocr-chip">屏显送达：{{ row.oxygenScreenHit }}</span>
                <p>{{ row.note }}</p>
              </div>
            </div>
          </div>
        </article>

        <!-- METRIC 04: Interactive 2048D Entity Cosine Threshold Calibrator -->
        <article class="an-card">
          <div class="an-card__top">
            <div>
              <span class="an-tag">METRIC 04 // INTERACTIVE THRESHOLD CALIBRATOR</span>
              <h3>阀门二（Q3）2048D 实体向量门禁 <code>τ</code> 灵敏度标定仪</h3>
            </div>
            <button type="button" class="reset-tau-btn" @click="tau = 0.44">复位标定值 τ=0.44</button>
          </div>

          <div class="tau-control">
            <label for="tau-slider" class="tau-control__label">
              <span>拖动调节余弦入图门禁 <code>τ</code>：</span>
              <strong :class="{ 'is-optimal': Math.abs(tau - 0.44) < 0.015 }">{{ tau.toFixed(2) }}</strong>
            </label>
            <input
              id="tau-slider"
              v-model.number="tau"
              type="range"
              min="0.28"
              max="0.56"
              step="0.01"
              class="tau-slider"
            />
            <div class="tau-stats">
              <span class="tau-stat tau-stat--ok">有效目标覆盖：{{ calibrationStats.trueCaptured }} / {{ calibrationStats.totalTrue }}</span>
              <span class="tau-stat" :class="calibrationStats.falseLeaked > 0 ? 'tau-stat--bad' : 'tau-stat--ok'">
                误召回噪声实体：{{ calibrationStats.falseLeaked }} 个
              </span>
            </div>
          </div>

          <div class="scatter-wrap">
            <svg
              viewBox="0 0 560 205"
              class="scatter-svg"
              role="img"
              aria-label="实体余弦得分与噪声边界分布图"
              @mouseleave="hoveredSample = null"
            >
              <rect x="44" y="16" :width="cosToX(0.38) - 44" height="154" fill="rgba(239, 68, 68, 0.08)" />
              <text x="52" y="31" class="svg-zone-label svg-zone-label--danger">假阳性高发噪声带 (&lt; 0.38)</text>

              <rect :x="cosToX(0.44)" y="16" :width="542 - cosToX(0.44)" height="154" fill="rgba(34, 197, 94, 0.07)" />
              <text :x="cosToX(0.44) + 8" y="31" class="svg-zone-label svg-zone-label--safe">高置信错字容错与直匹区 (≥ 0.44)</text>

              <line x1="44" y1="170" x2="542" y2="170" stroke="rgba(255,255,255,0.18)" />
              <line x1="44" y1="16" x2="44" y2="170" stroke="rgba(255,255,255,0.18)" />

              <g v-for="tk in [0.30, 0.38, 0.44, 0.60, 0.80, 0.95]" :key="tk">
                <line :x1="cosToX(tk)" y1="170" :x2="cosToX(tk)" y2="175" stroke="rgba(255,255,255,0.3)" />
                <text :x="cosToX(tk)" y="190" text-anchor="middle" class="svg-tick">{{ tk.toFixed(2) }}</text>
              </g>

              <line
                :x1="cosToX(tau)"
                y1="12"
                :x2="cosToX(tau)"
                y2="170"
                stroke="#fbbf24"
                stroke-width="2"
                stroke-dasharray="4 3"
              />
              <text :x="cosToX(tau)" y="10" text-anchor="middle" class="svg-tau-tag">τ = {{ tau.toFixed(2) }}</text>

              <g
                v-for="(pt, idx) in data.thresholdSamples"
                :key="pt.label"
                class="svg-pt"
                tabindex="0"
                @mouseenter="hoveredSample = pt"
                @focus="hoveredSample = pt"
                @blur="hoveredSample = null"
              >
                <circle
                  :cx="cosToX(pt.cosine)"
                  :cy="idfToY(pt.idf, idx)"
                  :r="hoveredSample?.label === pt.label ? 7 : 5.2"
                  :fill="pointColor(pt)"
                  stroke="#0b0d11"
                  stroke-width="1.5"
                />
                <text
                  :x="cosToX(pt.cosine) + (pt.cosine > 0.78 ? -8 : 8)"
                  :y="idfToY(pt.idf, idx) + 3.5"
                  :text-anchor="pt.cosine > 0.78 ? 'end' : 'start'"
                  class="svg-pt-label"
                >
                  {{ pt.label.split('（')[0] }}
                </text>
              </g>
            </svg>
          </div>

          <div class="an-insight-box">
            <span class="insight-badge">{{ hoveredSample ? `样本：${hoveredSample.label}` : '门禁 τ = 0.44 标定结论' }}</span>
            <p v-if="hoveredSample">
              提问「{{ hoveredSample.query }}」→ 余弦 <strong>{{ hoveredSample.cosine.toFixed(3) }}</strong>，IDF <strong>{{ hoveredSample.idf.toFixed(2) }}</strong>：
              {{
                hoveredSample.viaClue
                  ? '整句向量虽仅 0.323，但经查询端亲属称谓展开（外公→姥爷）精准入图，无需降低全局向量门禁。'
                  : hoveredSample.isTrueTarget
                    ? (hoveredSample.cosine >= tau ? '高于当前门禁，成功入图召回关联事件。' : '低于当前门禁，错失有效同音错字容错。')
                    : (hoveredSample.cosine >= tau && hoveredSample.idf >= 1.45 ? '⚠️ 门禁过低导致无关角色假阳性混入两跳扩展！' : '被 τ 门禁或 IDF ≥ 1.45 枢纽过滤安全拦截。')
              }}
            </p>
            <p v-else>
              若将门禁下调至 <code>0.30</code>，会同时放进女老师、刘征、张小伟等无关角色噪声并挤占上下文；锁定 <code>τ=0.44</code>（兼容刘佩强 <code>0.473</code> 错字）配合称谓线索展开，实现<strong>零噪声满召回</strong>。
            </p>
          </div>
        </article>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ANALYTICS_DATA } from './thesisArchitectureData'

const data = ANALYTICS_DATA
const selectedCorpusId = ref('wandering-earth')
const waterfallKey = ref('direct')
const tau = ref(0.44)
const hoveredSample = ref(null)

const activeCorpus = computed(() => (
  data.corpusProfiles.find((c) => c.id === selectedCorpusId.value) || data.corpusProfiles[0]
))

const corpusBars = computed(() => {
  const c = activeCorpus.value
  const maxRef = Math.max(c.frames2048d, c.alignedDialogues, 500)
  return [
    {
      label: 'A3 原画帧采样与 2,048 维稠密向量索引',
      display: `${c.frames2048d.toLocaleString()} 帧`,
      pct: Math.max(12, Math.round((c.frames2048d / maxRef) * 100)),
      color: '#38bdf8',
      gradient: 'linear-gradient(90deg, rgba(56,189,248,0.45), #38bdf8)'
    },
    {
      label: 'A2 词级语音转写 + 0.2s 画面字幕对齐原话',
      display: `${c.alignedDialogues.toLocaleString()} 条`,
      pct: Math.max(12, Math.round((c.alignedDialogues / maxRef) * 100)),
      color: '#4ade80',
      gradient: 'linear-gradient(90deg, rgba(34,197,94,0.45), #22c55e)'
    },
    {
      label: 'A4 阀门一 · 实体—事件成员边与时序邻接边',
      display: `${c.graphEdges.toLocaleString()} 条边`,
      pct: Math.max(10, Math.round((c.graphEdges / maxRef) * 100)),
      color: '#fbbf24',
      gradient: 'linear-gradient(90deg, rgba(245,158,11,0.45), #f59e0b)'
    }
  ]
})

const activeWaterfall = computed(() => data.stageWaterfalls[waterfallKey.value])

const retrievalTotalSeconds = computed(() => {
  const sum = activeWaterfall.value.stages
    .filter((s) => ['Q2', 'Q3', 'Q4'].includes(s.code))
    .reduce((acc, s) => acc + s.seconds, 0)
  return sum.toFixed(2)
})

const retrievalSharePercent = computed(() => (
  ((Number(retrievalTotalSeconds.value) / activeWaterfall.value.totalSeconds) * 100).toFixed(1)
))

function cosToX(cos) {
  const c = Math.max(0.28, Math.min(0.98, cos))
  if (c <= 0.55) {
    return 44 + ((c - 0.28) / 0.27) * 316
  }
  return 360 + ((c - 0.55) / 0.43) * 176
}

function idfToY(idf, idx) {
  const manualY = [54, 78, 46, 108, 128, 140, 154, 96, 74, 52]
  if (manualY[idx] != null) return manualY[idx]
  const clamped = Math.max(1.05, Math.min(2.85, idf))
  return Math.max(26, Math.min(158, 158 - ((clamped - 1.05) / 1.8) * 124))
}

function pointColor(pt) {
  if (pt.viaClue) return '#38bdf8'
  if (pt.isTrueTarget) {
    return pt.cosine >= tau.value ? '#22c55e' : '#fbbf24'
  }
  return pt.cosine >= tau.value && pt.idf >= 1.45 ? '#ef4444' : '#64748b'
}

const calibrationStats = computed(() => {
  let totalTrue = 0
  let trueCaptured = 0
  let falseLeaked = 0
  for (const pt of data.thresholdSamples) {
    if (pt.isTrueTarget) {
      totalTrue++
      if (pt.viaClue || (pt.cosine >= tau.value && pt.idf >= 1.45)) {
        trueCaptured++
      }
    } else if (pt.cosine >= tau.value && pt.idf >= 1.45) {
      falseLeaked++
    }
  }
  return { totalTrue, trueCaptured, falseLeaked }
})
</script>

<style scoped>
.an-section {
  scroll-margin-top: 78px;
  padding: 52px 24px 60px;
  background: #0d0f13;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.an-head {
  margin-bottom: 24px;
}

.an-eyebrow {
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0.14em;
  color: #8cf5c0;
  margin-bottom: 8px;
}

.an-head h2 {
  font-family: var(--font-display);
  font-size: clamp(22px, 2.2vw, 30px);
  font-weight: 650;
  color: #f6f5f1;
  margin-bottom: 8px;
}

.an-lead {
  font-size: 13.5px;
  line-height: 1.65;
  color: rgba(244, 242, 238, 0.64);
  max-width: 74ch;
}

.an-lead code,
.an-card code {
  font-family: var(--font-mono);
  font-size: 11.5px;
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.08);
  color: #fde68a;
}

/* Strict 2x2 Equal-Height Bento Grid */
.an-bento {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
  align-items: stretch;
}

.an-card {
  display: flex;
  flex-direction: column;
  gap: 14px;
  height: 100%;
  padding: 18px 20px;
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.11);
  background: #13161d;
}

.an-card__top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.an-tag {
  display: block;
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.1em;
  color: rgba(244, 242, 238, 0.48);
  margin-bottom: 4px;
}

.an-card__top h3 {
  font-family: var(--font-display);
  font-size: 17px;
  font-weight: 650;
  color: #ffffff;
}

.an-kpi-pill {
  padding: 3px 9px;
  border-radius: 999px;
  background: rgba(56, 189, 248, 0.14);
  border: 1px solid rgba(56, 189, 248, 0.42);
  color: #bae6fd;
  font-family: var(--font-mono);
  font-size: 10.5px;
  white-space: nowrap;
}

.an-kpi-pill--amber {
  background: rgba(34, 197, 94, 0.16);
  border-color: rgba(74, 222, 128, 0.45);
  color: #bbf7d0;
}

/* Chart 1 Corpus Profile */
.case-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.case-tab {
  padding: 5px 10px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: #0e1116;
  color: rgba(244, 242, 238, 0.65);
  font-size: 11.5px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.case-tab.is-active {
  border-color: rgba(56, 189, 248, 0.55);
  background: rgba(14, 42, 62, 0.55);
  color: #ffffff;
}

.corpus-stats-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
}

.corpus-stat {
  padding: 9px 10px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  background: #0d1016;
}

.corpus-stat span {
  display: block;
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: rgba(244, 242, 238, 0.5);
  margin-bottom: 4px;
}

.corpus-stat strong {
  font-family: var(--font-mono);
  font-size: 15px;
  color: #f4f2ee;
  font-variant-numeric: tabular-nums;
}

.latency-bars {
  display: flex;
  flex-direction: column;
  gap: 11px;
}

.lat-row__head {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: rgba(244, 242, 238, 0.84);
  margin-bottom: 5px;
}

.lat-row__val {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}

.lat-track {
  height: 10px;
  border-radius: 999px;
  background: #0b0d11;
  border: 1px solid rgba(255, 255, 255, 0.07);
  overflow: hidden;
}

.lat-fill {
  height: 100%;
  border-radius: 999px;
  transition: width 0.35s cubic-bezier(0.22, 1, 0.36, 1);
}

.an-insight-box {
  margin-top: auto;
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: #0c0e13;
}

.insight-badge {
  display: inline-block;
  font-family: var(--font-mono);
  font-size: 10px;
  padding: 1px 7px;
  border-radius: 4px;
  background: rgba(140, 245, 192, 0.15);
  color: #8cf5c0;
  margin-bottom: 5px;
}

.an-insight-box p {
  font-size: 12px;
  line-height: 1.55;
  color: rgba(244, 242, 238, 0.76);
}

/* Chart 2 Waterfall */
.waterfall-switch {
  display: inline-flex;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  overflow: hidden;
}

.wf-btn {
  height: 28px;
  padding: 0 10px;
  border: 0;
  background: #0e1117;
  color: rgba(244, 242, 238, 0.62);
  font-family: var(--font-mono);
  font-size: 10.5px;
  cursor: pointer;
}

.wf-btn.is-active {
  background: rgba(34, 197, 94, 0.2);
  color: #bbf7d0;
}

.wf-sub {
  font-family: var(--font-mono);
  font-size: 11px;
  color: rgba(244, 242, 238, 0.62);
}

.wf-stacked-bar {
  display: flex;
  height: 12px;
  border-radius: 6px;
  overflow: hidden;
  background: #0b0d11;
  gap: 2px;
}

.wf-seg {
  height: 100%;
  transition: width 0.3s ease;
}

.wf-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.wf-row {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr) 150px;
  gap: 9px;
  align-items: center;
}

.wf-code {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 22px;
  border-radius: 4px;
  border: 1px solid;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
}

.wf-main__top {
  display: flex;
  justify-content: space-between;
  font-size: 11.5px;
  color: rgba(244, 242, 238, 0.86);
  margin-bottom: 3px;
}

.wf-main__top strong {
  font-family: var(--font-mono);
  font-size: 11px;
}

.wf-main__top small {
  color: rgba(244, 242, 238, 0.45);
}

.wf-mini-track {
  height: 5px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.06);
  overflow: hidden;
}

.wf-mini-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.3s ease;
}

.wf-note {
  font-family: var(--font-mono);
  font-size: 10px;
  color: rgba(244, 242, 238, 0.5);
  text-align: right;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Chart 3 Ablation */
.ablation-list {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  flex: 1;
  gap: 9px;
}

.ab-card {
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: #0e1117;
}

.ab-card--bad {
  border-color: rgba(239, 68, 68, 0.45);
  background: linear-gradient(90deg, rgba(60, 18, 18, 0.32), #0f1116);
}

.ab-card--best {
  border-color: rgba(74, 222, 128, 0.52);
  background: linear-gradient(90deg, rgba(18, 52, 34, 0.4), #0f1217);
}

.ab-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 7px;
}

.ab-card__head strong {
  font-size: 12.5px;
  color: #ffffff;
  margin-right: 7px;
}

.ab-tag {
  font-family: var(--font-mono);
  font-size: 9.5px;
  padding: 1px 5px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.08);
  color: rgba(244, 242, 238, 0.7);
}

.ab-scores {
  display: flex;
  gap: 10px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: rgba(244, 242, 238, 0.68);
}

.ab-scores b {
  color: #8cf5c0;
}

.ab-card--bad .ab-scores b {
  color: #fca5a5;
}

.ab-dual-bars {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 7px;
}

.ab-bar-group {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 10.5px;
  color: rgba(244, 242, 238, 0.56);
}

.ab-track {
  flex: 1;
  height: 6px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.07);
  overflow: hidden;
}

.ab-fill--recall { height: 100%; background: #22c55e; }
.ab-fill--speaker { height: 100%; background: #38bdf8; }
.ab-card--bad .ab-fill--recall,
.ab-card--bad .ab-fill--speaker { background: #ef4444; }

.ab-bar-group em {
  font-style: normal;
  font-family: var(--font-mono);
  font-size: 10px;
  color: rgba(244, 242, 238, 0.8);
}

.ab-foot {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
}

.ab-ocr-chip {
  font-family: var(--font-mono);
  font-size: 9.5px;
  padding: 1px 6px;
  border-radius: 3px;
  background: rgba(245, 158, 11, 0.16);
  color: #fde68a;
  flex-shrink: 0;
}

.ab-foot p {
  font-size: 11px;
  color: rgba(244, 242, 238, 0.62);
}

/* Chart 4 Threshold Calibrator */
.reset-tau-btn {
  height: 27px;
  padding: 0 9px;
  border-radius: 5px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: #0e1117;
  color: #8cf5c0;
  font-family: var(--font-mono);
  font-size: 10.5px;
  cursor: pointer;
}

.tau-control {
  padding: 10px 12px;
  border-radius: 8px;
  background: #0d1016;
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.tau-control__label {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: rgba(244, 242, 238, 0.82);
  margin-bottom: 6px;
}

.tau-control__label strong {
  font-family: var(--font-mono);
  font-size: 14px;
  color: #fbbf24;
}

.tau-control__label strong.is-optimal {
  color: #4ade80;
}

.tau-slider {
  width: 100%;
  accent-color: #22c55e;
  cursor: pointer;
}

.tau-stats {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  margin-top: 6px;
  font-family: var(--font-mono);
  font-size: 10.5px;
}

.tau-stat--ok { color: #86efac; }
.tau-stat--bad { color: #fca5a5; }

.scatter-wrap {
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: #0a0c10;
  padding: 8px 6px 4px;
}

.scatter-svg {
  width: 100%;
  height: auto;
  display: block;
}

.svg-zone-label {
  font-family: var(--font-mono);
  font-size: 9.5px;
}
.svg-zone-label--danger { fill: rgba(252, 165, 165, 0.8); }
.svg-zone-label--safe { fill: rgba(134, 239, 172, 0.8); }

.svg-tick {
  font-family: var(--font-mono);
  font-size: 9.5px;
  fill: rgba(244, 242, 238, 0.55);
}

.svg-tau-tag {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  fill: #fde68a;
}

.svg-pt {
  cursor: pointer;
}

.svg-pt-label {
  font-size: 9.5px;
  fill: rgba(244, 242, 238, 0.78);
}

@media (max-width: 1180px) {
  .an-bento {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 680px) {
  .an-section {
    padding: 36px 16px 44px;
  }
  .corpus-stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .wf-row {
    grid-template-columns: 32px minmax(0, 1fr);
  }
  .wf-note {
    display: none;
  }
  .ab-dual-bars {
    grid-template-columns: 1fr;
  }
}
</style>
