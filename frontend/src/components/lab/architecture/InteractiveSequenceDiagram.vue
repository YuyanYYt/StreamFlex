<template>
  <div class="seq-card">
    <!-- Top HUD Bar -->
    <div class="seq-hud-top">
      <div class="seq-hud-left">
        <span class="seq-live-dot">
          <i></i>
          SEQUENCE TIMELINE // 6 LIFELINES
        </span>

        <div class="seq-scenario-pills" role="tablist" aria-label="选择时序推演场景">
          <button
            v-for="sc in scenarios"
            :key="sc.id"
            type="button"
            role="tab"
            class="seq-pill"
            :class="{ 'is-active': activeScenarioId === sc.id }"
            :aria-selected="activeScenarioId === sc.id"
            @click="selectScenario(sc.id)"
          >
            <span class="seq-pill-dot" :style="{ background: sc.color }"></span>
            {{ sc.shortLabel }}
          </button>
        </div>
      </div>

      <div class="seq-hud-right">
        <span class="seq-clock">
          STEP {{ String(activeStepIdx + 1).padStart(2, '0') }}/{{ currentScenario.events.length }} ·
          {{ currentEvent?.atLabel || 'T+0.00s' }}
        </span>
        <div class="seq-controls">
          <button type="button" class="seq-btn seq-btn--play" @click="togglePlay">
            <i :class="playing ? 'fa-solid fa-pause' : 'fa-solid fa-play'"></i>
            <span>{{ playing ? '暂停' : '动态推演' }}</span>
          </button>
          <button type="button" class="seq-btn" :disabled="playing" @click="stepNext">单步</button>
          <button type="button" class="seq-btn" @click="showAllSteps">全显</button>
        </div>
      </div>
    </div>

    <!-- Dot-Matrix Sequence Arena -->
    <div class="seq-arena-scroll">
      <div ref="arenaRef" class="seq-arena" :style="{ height: `${arenaHeight}px` }">
        <!-- Pinned Service Lifeline Headers -->
        <div class="seq-lifeline-headers">
          <div
            v-for="(lf, idx) in lifelines"
            :key="lf.id"
            class="lf-header"
            :class="{
              'is-involved': isLifelineActive(idx),
              [`is-${lf.tone}`]: true
            }"
            :style="{ left: `${lifelineX(idx)}px` }"
          >
            <span class="lf-port"></span>
            <strong>{{ lf.name }}</strong>
            <small>{{ lf.sub }}</small>
          </div>
        </div>

        <!-- SVG Lifelines, Activation Bars, Curved Signal Wires & Animated Orbs -->
        <svg class="seq-svg" :viewBox="`0 0 ${arenaWidth} ${arenaHeight}`">
          <defs>
            <filter id="seq-orb-glow" x="-120%" y="-120%" width="340%" height="340%">
              <feGaussianBlur stdDeviation="3.5" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
            <marker id="seq-arr-online" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto">
              <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#4ade80" />
            </marker>
            <marker id="seq-arr-offline" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto">
              <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#38bdf8" />
            </marker>
            <marker id="seq-arr-review" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto">
              <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#fbbf24" />
            </marker>
            <marker id="seq-arr-return" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
              <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#94a3b8" />
            </marker>
          </defs>

          <!-- Vertical Lifeline Rails + Execution Activation Spans -->
          <g v-for="(lf, lIdx) in lifelines" :key="`rail-${lf.id}`">
            <line
              :x1="lifelineX(lIdx)"
              y1="74"
              :x2="lifelineX(lIdx)"
              :y2="arenaHeight - 28"
              :stroke="isLifelineActive(lIdx) ? 'rgba(140, 245, 192, 0.34)' : 'rgba(255, 255, 255, 0.09)'"
              stroke-width="1.2"
              stroke-dasharray="3 5"
            />

            <!-- Glowing Activation Bar on Lifeline for active spans -->
            <rect
              v-for="(act, aIdx) in lifelineActivations(lIdx)"
              :key="`act-${lIdx}-${aIdx}`"
              :x="lifelineX(lIdx) - 4"
              :y="act.y1"
              width="8"
              :height="Math.max(16, act.y2 - act.y1)"
              rx="4"
              :fill="act.fill"
              :stroke="act.stroke"
              stroke-width="1"
            />
          </g>

          <!-- Horizontal Laser Time Playhead -->
          <g v-if="currentEvent">
            <line
              x1="36"
              :y1="eventY(activeStepIdx)"
              :x2="arenaWidth - 36"
              :y2="eventY(activeStepIdx)"
              stroke="rgba(74, 222, 128, 0.16)"
              stroke-width="24"
            />
          </g>

          <!-- Sequence Signal Arcs -->
          <g
            v-for="(ev, idx) in renderedEvents"
            :key="`${currentScenario.id}-${idx}`"
            class="seq-event-group"
            :class="{
              'is-future': idx > unlockedStepIdx,
              'is-current': idx === activeStepIdx
            }"
            @click="focusStep(idx)"
          >
            <!-- Hit area -->
            <path :d="ev.d" fill="none" stroke="transparent" stroke-width="20" />

            <!-- Glow halo on current step -->
            <path
              v-if="idx === activeStepIdx"
              :d="ev.d"
              fill="none"
              :stroke="ev.glow"
              stroke-width="5.5"
              stroke-linecap="round"
            />

            <!-- Curved Bezier Signal Wire -->
            <path
              :d="ev.d"
              fill="none"
              :stroke="ev.stroke"
              :stroke-width="idx === activeStepIdx ? 2.1 : 1.35"
              :stroke-dasharray="ev.isReturn ? '5 4' : undefined"
              :marker-end="ev.marker"
              stroke-linecap="round"
            />

            <!-- Sender & Receiver Circular Port Pins -->
            <circle :cx="ev.x0" :cy="ev.y0" r="3.6" :fill="ev.orb" />
            <circle :cx="ev.x3" :cy="ev.y3" r="3.6" :fill="ev.orb" />

            <!-- Travelling Phosphor Orb -->
            <circle
              v-if="idx <= unlockedStepIdx"
              :cx="seqOrbPos(ev, idx).x"
              :cy="seqOrbPos(ev, idx).y"
              :r="idx === activeStepIdx ? 4.2 : 2.8"
              :fill="ev.orb"
              filter="url(#seq-orb-glow)"
            />

            <!-- Floating Interactive Message Capsule -->
            <g :transform="`translate(${ev.labelX}, ${ev.labelY})`">
              <rect
                :x="-ev.boxW / 2"
                y="-12"
                :width="ev.boxW"
                height="23"
                rx="6"
                :fill="idx === activeStepIdx ? '#1e262f' : '#181b21'"
                :stroke="idx === activeStepIdx ? ev.orb : 'rgba(255,255,255,0.14)'"
                :stroke-width="idx === activeStepIdx ? 1.3 : 0.9"
              />
              <text x="0" y="3.5" text-anchor="middle" class="seq-msg-text">
                [{{ ev.stage }}] {{ ev.title }} · {{ ev.latency }}
              </text>
            </g>

            <!-- Left Timestamp Margin Readout -->
            <text x="16" :y="ev.y0 + 4" class="seq-time-margin">{{ ev.atLabel }}</text>
          </g>
        </svg>

        <!-- Bottom HUD -->
        <div class="seq-hud-bottom">
          <span class="seq-badge">SIGNAL WIRE // SEQUENCE LIFELINES</span>
          <span class="seq-hint">点击任意信号弧线可检视精确 RPC / SQL / 多模态消息载荷</span>
          <span class="seq-badge">{{ currentScenario.totalLabel }}</span>
        </div>
      </div>
    </div>

    <!-- Selected Sequence Message Wire-Protocol Inspector -->
    <div v-if="currentEvent" class="seq-inspector">
      <div class="seq-inspector__head">
        <div class="seq-inspector__left">
          <span class="seq-step-chip">{{ currentEvent.stage }}</span>
          <strong>
            {{ lifelines[currentEvent.from].name }} → {{ lifelines[currentEvent.to].name }} ：{{ currentEvent.title }}
          </strong>
        </div>
        <div class="seq-inspector__meta">
          <span>时刻 {{ currentEvent.atLabel }}</span>
          <span>·</span>
          <span class="seq-lat-pill">耗时 {{ currentEvent.latency }}</span>
        </div>
      </div>
      <p class="seq-inspector__desc">{{ currentEvent.desc }}</p>
      <pre class="seq-inspector__payload"><code>{{ currentEvent.payload }}</code></pre>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const lifelines = [
  { id: 'player', name: 'PLAYER UI', sub: 'Vue 3 · <video> 寻址', tone: 'online' },
  { id: 'spring', name: 'SPRING API', sub: ':8080 鉴权与网关', tone: 'online' },
  { id: 'agent', name: 'STORY AGENT', sub: ':8090 Q1/Q4/Q8 编排', tone: 'online' },
  { id: 'pg', name: 'PGVECTOR + GRAPH', sub: 'Q2 帧向量 · Q3 两跳图', tone: 'offline' },
  { id: 'vision', name: 'SEED-2.1 VISION', sub: '2048D 编码 · Q6 核验', tone: 'review' },
  { id: 'glm', name: 'GLM-5.4 VALVE-III', sub: 'Q5 说话人归属成文', tone: 'online' }
]

const scenarios = [
  {
    id: 'review-loop',
    shortLabel: '01 · 跨模态 Q5⇄Q6 核验闭环 (41.8s)',
    totalLabel: 'TOTAL 41.84s · 含 12s 原片音画复核',
    color: '#f59e0b',
    events: [
      {
        from: 0, to: 1, stage: 'REQ', atLabel: 'T+0.00s', latency: '12ms', tone: 'online', isReturn: false,
        title: 'POST /api/story-ai/chat (外公怎么死的)',
        desc: '前端播放器携带当前影片 ID、签名流 SHA-256 摘要与锚点时码发起剧情问答。',
        payload: 'POST /api/story-ai/chat  { "mediaId": "movie-admin-1fab395cbd", "playbackDigest": "92e070b6...", "anchorSeconds": 3480 }'
      },
      {
        from: 1, to: 2, stage: 'Q1', atLabel: 'T+0.02s', latency: '1.21s', tone: 'online', isReturn: false,
        title: '校验播放权限并锁定版本 + 极速意图路由',
        desc: 'Spring 网关透传内部令牌至 FastAPI Agent；锁定 aca4a176 证据版本，Seed-2.1 关闭思考在 1.21s 内输出模态与全片范围意图。',
        payload: 'POST /v1/story-chat -> Intent { "scope": "whole", "evidence": "dialogue", "kinship_clue": "刘启的外公 -> 姥爷/外孙" }'
      },
      {
        from: 2, to: 4, stage: 'Q2a', atLabel: 'T+1.23s', latency: '0.26s', tone: 'offline', isReturn: false,
        title: '单次编码 2,048 维多模态查询向量',
        desc: '整轮问答仅调用一次多模态 Embedding 接口将用户问题映射至 2,048 维单位向量空间。',
        payload: 'ArkEmbeddings.multimodal(dim=2048) -> q_vec: float32[2048] (L2 normalized)'
      },
      {
        from: 2, to: 3, stage: 'Q2b+Q3', atLabel: 'T+1.49s', latency: '0.19s', tone: 'offline', isReturn: false,
        title: '帧向量 HNSW 初筛 + 阀门二两跳图谱 SQL',
        desc: 'PostgreSQL 并发执行原画帧余弦检索（≥0.30）与同版关系图两跳扩展（外公→姥爷→韩子昂），0 外部网络 RTT 取回 55–61m 13 条关键原证。',
        payload: 'SELECT * FROM story_relations WHERE version_id=$1 AND (alias = ANY($2) OR (1 - (vec <=> $3) >= 0.44 AND idf >= 1.45)) /* 2-hop bucket=24s */'
      },
      {
        from: 3, to: 2, stage: 'Q4', atLabel: 'T+1.68s', latency: '0.05s', tone: 'online', isReturn: true,
        title: '屏显 4合1 折叠 + 前后状态配对 + 18.5k/22k 装箱',
        desc: '在 Agent 内存折叠连续 4 条「氧气剩余1%」屏显保首尾时码，配对 54:35 坠落与 58:05 呼救，拼入同场概要生成 ≤23,200 字上下文。',
        payload: 'Q4_Pack { base_quota: 18500, merged_dialogue: 21480, ocr_folded: "4x[氧气剩余1%]->E2342", state_pairs: 2 }'
      },
      {
        from: 2, to: 5, stage: 'Q5#1', atLabel: 'T+1.73s', latency: '7.82s', tone: 'online', isReturn: false,
        title: '阀门三首轮判断：检出冰楼受困细节待核验',
        desc: 'GLM-5.4 发现竖井坠落后韩子昂仍有呼救与屏显记录，输出结构化核验请求，指定复核 58:01–58:13 原片音画。',
        payload: 'Valve3_Pass1 -> { "status": "need_source_review", "refs": ["E2342", "E2224"], "hint": "核对58:01-58:13韩子昂姿态与手腕屏显" }'
      },
      {
        from: 2, to: 4, stage: 'Q6', atLabel: 'T+9.55s', latency: '14.20s', tone: 'review', isReturn: false,
        title: '定点截取 58:01–58:13 (12s) 原片帧与同期音轨核验',
        desc: 'review_location 校验锚点命中韩子昂遇难场（拦截片头误回看），截取 12s 窗口交多模态模型直读画面与原声。',
        payload: 'Q6_Verify [3481480ms..3493480ms] -> Observation: "跌坐冻硬旧沙发急促喘息，冰屑掉落，手腕屏显明确写着 氧气剩余1%"'
      },
      {
        from: 4, to: 2, stage: 'Q6→Q4', atLabel: 'T+23.75s', latency: '0.03s', tone: 'review', isReturn: true,
        title: '写回可追溯独立观察并置顶重编上下文',
        desc: '将原片核验观察作为高优先级独立证据写回 Q4，保留精确核验窗口 [3481.48s, 3493.48s]。',
        payload: 'AppendVerifiedObservation(ref="E2342", window=[3481.48, 3493.48], modality="frames+audio")'
      },
      {
        from: 2, to: 5, stage: 'Q5#2', atLabel: 'T+23.78s', latency: '17.61s', tone: 'online', isReturn: false,
        title: '阀门三二次综合成文：严分画面直证与因果推断',
        desc: 'GLM-5.4 融合原话与原片观察，准确写出“冰封旧楼被困后氧气耗尽”，绑定 E2342 与 E2224 原始证据编号。',
        payload: 'GLM-5.4(effort="medium") -> Answer + InlineLinks([#clip-C1, #clip-C2, #clip-C3])'
      },
      {
        from: 2, to: 0, stage: 'Q8', atLabel: 'T+41.39s', latency: '0.45s', tone: 'online', isReturn: true,
        title: '生成 #clip-C* 短语锚点与缩略图卡，驱动播放器跳帧',
        desc: '合并 <30s 邻近时段抽取代表帧缩略图，经 Spring 返回前端；点击正文短语即刻令 <video> 跳转至 58:01.48 复核。',
        payload: '200 OK { "reply": "...[氧气剩余1%](#clip-C3)...", "citations": [{ "id": "C1", "startSeconds": 3481.48, "endSeconds": 3493.48 }] }'
      }
    ]
  },
  {
    id: 'direct-fast',
    shortLabel: '02 · 常规免回看极速直通 (16.2s)',
    totalLabel: 'TOTAL 16.18s · 首字 2.28s (85% 场景)',
    color: '#22c55e',
    events: [
      {
        from: 0, to: 1, stage: 'REQ', atLabel: 'T+0.00s', latency: '10ms', tone: 'online', isReturn: false,
        title: 'POST /api/story-ai/chat (刘启是怎么样的一个人他爸爸呢)',
        desc: '观众在播放页发起双人物全片画像提问。',
        payload: 'POST /api/story-ai/chat { "mediaId": "movie-admin-1fab395cbd", "messages": [{"role":"user","content":"刘启是怎么样的一个人他爸爸呢"}] }'
      },
      {
        from: 1, to: 2, stage: 'Q1', atLabel: 'T+0.01s', latency: '1.21s', tone: 'online', isReturn: false,
        title: '锁定同片快照 + 无思考意图识别 (evidence=dialogue)',
        desc: '确认无需前置看画面，且 PostgreSQL 同版关系图就绪，直入三阀门快速通道。',
        payload: 'Q1_Intent -> { "evidence": "dialogue", "scope": "whole", "attitude_change": false, "seconds": 1.213 }'
      },
      {
        from: 2, to: 4, stage: 'Q2a', atLabel: 'T+1.22s', latency: '0.49s', tone: 'offline', isReturn: false,
        title: '编码一次 2,048 维问题向量',
        desc: '获取跨模态对齐的 2,048 维查询向量供帧检索与实体匹配共用。',
        payload: 'EmbedQuery("刘启是怎么样的一个人他爸爸呢") -> 0.498s'
      },
      {
        from: 2, to: 3, stage: 'Q2b+Q3', atLabel: 'T+1.72s', latency: '0.09s', tone: 'offline', isReturn: false,
        title: '1,461 条基础召回 + 父子关系边两跳补回 558 条原话',
        desc: '沿【刘启—刘培强—韩子昂】关系边跨越 136 分钟补齐海滩露营、监护人托付、十年隔阂与点燃木星全部关键场。',
        payload: 'HybridRetrieve -> { base_rows: 1461, graph_originals: 558, retrieval_db_ms: 85 }'
      },
      {
        from: 3, to: 2, stage: 'Q4', atLabel: 'T+1.81s', latency: '0.04s', tone: 'online', isReturn: true,
        title: '双槽隔离装箱 + 逐话轮同场概要防李一一错归',
        desc: '挂载 scene:5352000 同场人物分工概要，确保模型区分“刘启提议点燃木星”与“李一一改写程序”。',
        payload: 'Q4_Context -> 22,940 chars (base 18.5k protected + scene speaker alignment)'
      },
      {
        from: 2, to: 5, stage: 'Q5', atLabel: 'T+1.85s', latency: '14.10s', tone: 'online', isReturn: false,
        title: '阀门三一次流式成文（免 Q6 视频解码 · 首字 2.28s）',
        desc: '证据链自洽完备（review=none），GLM-5.4 一次输出完整父子对比分析并内联 10 处原话引用。',
        payload: 'GLM-5.4(review="none") -> first_token: 2.28s, total: 14.10s, cited_refs: 10'
      },
      {
        from: 5, to: 0, stage: 'Q8', atLabel: 'T+15.95s', latency: '0.23s', tone: 'online', isReturn: true,
        title: '交付正文与 10 处跨全片跳帧锚点卡片',
        desc: '总耗时仅 16.18s 完成长片双人物深度问答，零说话人错归。',
        payload: 'DeliverViewerResult -> elapsed: 16.176s, inline_clips: C1..C10'
      }
    ]
  },
  {
    id: 'visual-direct',
    shortLabel: '03 · 显式时码直调 Q6 核验 (35.5s)',
    totalLabel: 'TOTAL 35.50s · 连续动作直读',
    color: '#38bdf8',
    events: [
      {
        from: 0, to: 2, stage: 'Q1', atLabel: 'T+0.00s', latency: '1.21s', tone: 'online', isReturn: false,
        title: '提交 01:54:00 画面提问 → 判定须先行调用 Q6 (visual)',
        desc: '观众追问“酒瓶是整瓶撞碎还是先把酒倒出来”，Q1 识别出显式时码与连续动作辨析需求。',
        payload: 'Intent { "evidence": "visual", "explicit_anchor_ms": 6840000 }'
      },
      {
        from: 2, to: 3, stage: 'Q2+Q3', atLabel: 'T+1.21s', latency: '0.44s', tone: 'offline', isReturn: false,
        title: '围绕 01:54:00 锚点召回前后对白与【伏特加】道具链',
        desc: '锁定 E31“加加林时代不允许带酒”与 E1852“新年快乐”精确时码边界。',
        payload: 'AnchorRetrieve(center=6840s, ±6s) -> refs: ["E31", "E1852"]'
      },
      {
        from: 2, to: 4, stage: 'Q6', atLabel: 'T+1.65s', latency: '19.24s', tone: 'review', isReturn: false,
        title: '免首轮猜测，先行截取 01:53:54–01:54:06 连续视频流核验',
        desc: '跳过冗余首轮文本试探，直接裁取 12s 视频与原声送多模态核验：确认完整酒瓶坠落砸碎迸溅起火。',
        payload: 'Q6_DirectVideoReview [6834s..6846s] -> "完整酒瓶直砸机房设备碎裂迸溅，无预先倾倒动作"'
      },
      {
        from: 4, to: 5, stage: 'Q4→Q5', atLabel: 'T+20.89s', latency: '14.36s', tone: 'online', isReturn: false,
        title: '观察记录 E2435 置顶装入 Q4 → 阀门三精确还原动作时序',
        desc: 'GLM-5.4 基于实片连续帧观察给出零歧义定论。',
        payload: 'Q5_Synthesis(refs=["E31", "E1852", "E2435"]) -> 14.355s'
      },
      {
        from: 5, to: 0, stage: 'Q8', atLabel: 'T+35.25s', latency: '0.25s', tone: 'online', isReturn: true,
        title: '返回动作定论与 12s 已核验原片跳转卡',
        desc: '前端播放器一键回放空间站砸瓶引燃瞬间。',
        payload: 'Citations: C1(01:53:43), C2(01:53:50), C3(01:53:54-01:54:06 核验窗口)'
      }
    ]
  },
  {
    id: 'offline-ingest',
    shortLabel: '04 · 离线建库与原子发布 (A1–A5)',
    totalLabel: 'ATOMIC PUBLISH // SHA-256 强门禁',
    color: '#7dd3fc',
    events: [
      {
        from: 1, to: 2, stage: 'A1', atLabel: 'STAGE 01', latency: '互斥锁', tone: 'offline', isReturn: false,
        title: '管理端提交片源 → 计算 SHA-256 并判别版本复用/迁移',
        desc: '相同校验和且帧索引+图谱就绪时直接毫秒级复用；新片建立候选版本工作目录。',
        payload: 'POST /v1/story-index-jobs { "sha256": "aca4a176...", "lock": "ACQUIRED" }'
      },
      {
        from: 2, to: 4, stage: 'A2', atLabel: 'STAGE 02', latency: '10 并发', tone: 'offline', isReturn: false,
        title: '16kHz 60s±2s 词级转写 + 0.2s 字幕 OCR + 冲突原声复听',
        desc: '当稳定字幕与转写在称谓/人称/否定出现冲突时，自动裁取同期音频交 Seed-2.1 复听保留双出处。',
        payload: 'AlignAudioSubtitles(iou>=0.52, sim>=0.68) -> SeedRelistenOnConflict()'
      },
      {
        from: 2, to: 4, stage: 'A3', atLabel: 'STAGE 03', latency: '多粒度窗', tone: 'offline', isReturn: false,
        title: '2s 原帧 / 2s 短片 / 27s 场景描述 / 结构化事件 / 120s 章节',
        desc: '统一使用原片绝对时码生成五层视觉与时序语义证据。',
        payload: 'TemporalSample(frame=2s, clip=2s/1s, scene=27s/24s, chapter=120s)'
      },
      {
        from: 2, to: 5, stage: 'A4★', atLabel: 'VALVE I', latency: '阀门一', tone: 'offline', isReturn: false,
        title: '阀门一：过滤泛称归并别名 + 原帧向量单位化均值合成事件向量',
        desc: '构建人物-事件-物品二分图与时序邻接链，空实体图严禁标为就绪。',
        payload: 'BuildStoryGraph -> v_event = normalize(mean(unit(v_frame))) in R^2048'
      },
      {
        from: 2, to: 3, stage: 'A5', atLabel: 'STAGE 05', latency: 'ACID 事务', tone: 'online', isReturn: false,
        title: '原帧 2048D 向量入库 + 逐字节回读校验 + 原子切换活动指针',
        desc: '核对 SHA-256、七类行数、来源边与 pgvector 向量字节 100% 一致后提交事务，对在线问答立即可见。',
        payload: 'COMMIT PostgreSQL Transaction -> SwitchActiveVersionPointer(ready=true)'
      }
    ]
  }
]

const arenaRef = ref(null)
const arenaWidth = ref(1280)
const activeScenarioId = ref('review-loop')
const activeStepIdx = ref(0)
const unlockedStepIdx = ref(99)
const playing = ref(false)
const animTime = ref(0)
let playTimer = null
let rafId = 0
let resizeObs = null

const currentScenario = computed(() => (
  scenarios.find((s) => s.id === activeScenarioId.value) || scenarios[0]
))

const arenaHeight = computed(() => Math.max(480, 142 + currentScenario.value.events.length * 64))

function syncArenaWidth() {
  const el = arenaRef.value
  if (!el) return
  arenaWidth.value = Math.max(1120, Math.round(el.clientWidth || 1280))
}

function lifelineX(idx) {
  const w = arenaWidth.value
  const padX = Math.max(132, Math.round(w * 0.095))
  return Math.round(padX + idx * ((w - padX * 2) / 5))
}

function eventY(idx) {
  return 132 + idx * 64
}

function cubicAt(p0, p1, p2, p3, t) {
  const u = 1 - t
  return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3
}

const TONE_MAP = {
  online: { stroke: 'rgba(34, 197, 94, 0.72)', glow: 'rgba(34, 197, 94, 0.22)', orb: '#4ade80', marker: 'url(#seq-arr-online)' },
  offline: { stroke: 'rgba(56, 189, 248, 0.75)', glow: 'rgba(56, 189, 248, 0.22)', orb: '#38bdf8', marker: 'url(#seq-arr-offline)' },
  review: { stroke: 'rgba(245, 158, 11, 0.85)', glow: 'rgba(245, 158, 11, 0.26)', orb: '#fbbf24', marker: 'url(#seq-arr-review)' }
}

const renderedEvents = computed(() => (
  currentScenario.value.events.map((ev, idx) => {
    const x0 = lifelineX(ev.from)
    const x3 = lifelineX(ev.to)
    const y0 = eventY(idx)
    const y3 = y0
    const goingRight = x3 >= x0
    const span = Math.abs(x3 - x0)
    const bow = ev.isReturn ? 8 : -8
    const x1 = x0 + (goingRight ? span * 0.34 : -span * 0.34)
    const y1 = y0 + bow
    const x2 = x3 + (goingRight ? -span * 0.34 : span * 0.34)
    const y2 = y3 + bow
    const d = `M ${x0} ${y0} C ${x1} ${y1}, ${x2} ${y2}, ${x3} ${y3}`

    const pal = TONE_MAP[ev.tone] || TONE_MAP.online
    const fullText = `[${ev.stage}] ${ev.title} · ${ev.latency}`
    const boxW = Math.min(476, Math.max(196, fullText.length * 10.8 + 26))
    const rawMidX = (x0 + x3) * 0.5
    const labelX = Math.min(arenaWidth.value - 32 - boxW / 2, Math.max(88 + boxW / 2, rawMidX))
    // Always position message capsule uniformly above the signal curve so adjacent rows never collide!
    const labelY = y0 - 20

    return {
      ...ev,
      d,
      x0, y0, x1, y1, x2, y2, x3, y3,
      stroke: pal.stroke,
      glow: pal.glow,
      orb: pal.orb,
      marker: ev.isReturn ? 'url(#seq-arr-return)' : pal.marker,
      boxW,
      labelX,
      labelY
    }
  })
))

const currentEvent = computed(() => (
  renderedEvents.value[activeStepIdx.value] || renderedEvents.value[0]
))

function isLifelineActive(lIdx) {
  const ev = currentEvent.value
  return ev && (ev.from === lIdx || ev.to === lIdx)
}

function lifelineActivations(lIdx) {
  const spans = []
  currentScenario.value.events.forEach((ev, idx) => {
    if (idx > unlockedStepIdx.value) return
    if (ev.to === lIdx || ev.from === lIdx) {
      const y = eventY(idx)
      const isRev = ev.tone === 'review'
      spans.push({
        y1: y - 10,
        y2: y + 12,
        fill: isRev ? 'rgba(245, 158, 11, 0.28)' : 'rgba(34, 197, 94, 0.24)',
        stroke: isRev ? 'rgba(251, 191, 36, 0.65)' : 'rgba(74, 222, 128, 0.55)'
      })
    }
  })
  return spans
}

function seqOrbPos(ev, idx) {
  const speed = idx === activeStepIdx.value ? 0.62 : 0.28
  const t = (animTime.value * speed + idx * 0.21) % 1
  return {
    x: cubicAt(ev.x0, ev.x1, ev.x2, ev.x3, t),
    y: cubicAt(ev.y0, ev.y1, ev.y2, ev.y3, t)
  }
}

function stopPlay() {
  playing.value = false
  if (playTimer) {
    clearTimeout(playTimer)
    playTimer = null
  }
}

function tickSequence() {
  if (!playing.value) return
  const total = currentScenario.value.events.length
  playTimer = setTimeout(() => {
    if (activeStepIdx.value < total - 1) {
      activeStepIdx.value += 1
      unlockedStepIdx.value = Math.max(unlockedStepIdx.value, activeStepIdx.value)
      tickSequence()
    } else {
      playing.value = false
      unlockedStepIdx.value = total - 1
    }
  }, 1150)
}

function togglePlay() {
  if (playing.value) {
    stopPlay()
    return
  }
  const total = currentScenario.value.events.length
  if (activeStepIdx.value >= total - 1) {
    activeStepIdx.value = 0
    unlockedStepIdx.value = 0
  } else {
    unlockedStepIdx.value = Math.max(unlockedStepIdx.value, activeStepIdx.value)
  }
  playing.value = true
  tickSequence()
}

function stepNext() {
  stopPlay()
  const total = currentScenario.value.events.length
  activeStepIdx.value = (activeStepIdx.value + 1) % total
  unlockedStepIdx.value = Math.max(unlockedStepIdx.value, activeStepIdx.value)
}

function showAllSteps() {
  stopPlay()
  unlockedStepIdx.value = currentScenario.value.events.length - 1
}

function focusStep(idx) {
  stopPlay()
  activeStepIdx.value = idx
  unlockedStepIdx.value = Math.max(unlockedStepIdx.value, idx)
}

function selectScenario(id) {
  stopPlay()
  activeScenarioId.value = id
  activeStepIdx.value = 0
  unlockedStepIdx.value = 99
}

onMounted(() => {
  syncArenaWidth()
  if (typeof ResizeObserver !== 'undefined' && arenaRef.value) {
    resizeObs = new ResizeObserver(syncArenaWidth)
    resizeObs.observe(arenaRef.value)
  } else {
    window.addEventListener('resize', syncArenaWidth)
  }
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)')
  const loop = (now) => {
    animTime.value = now * 0.001
    if (!reduce.matches) {
      rafId = requestAnimationFrame(loop)
    }
  }
  rafId = requestAnimationFrame(loop)
})

onBeforeUnmount(() => {
  stopPlay()
  cancelAnimationFrame(rafId)
  resizeObs?.disconnect()
  window.removeEventListener('resize', syncArenaWidth)
})
</script>

<style scoped>
.seq-card {
  border-radius: 14px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  background: #16171a;
  overflow: hidden;
  box-shadow: 0 26px 68px rgba(0, 0, 0, 0.5);
}

.seq-hud-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 11px 16px;
  background: rgba(11, 12, 14, 0.72);
  border-bottom: 1px solid rgba(255, 255, 255, 0.09);
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.05em;
}

.seq-hud-left,
.seq-hud-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.seq-live-dot {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: #22c55e;
  font-weight: 600;
}

.seq-live-dot i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #22c55e;
  box-shadow: 0 0 10px #22c55e;
}

.seq-scenario-pills {
  display: flex;
  gap: 5px;
  flex-wrap: wrap;
}

.seq-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 26px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: #1b1d22;
  color: rgba(244, 242, 238, 0.65);
  font-family: var(--font-mono);
  font-size: 10px;
  cursor: pointer;
  transition: all 0.16s ease;
}

.seq-pill:hover {
  color: #ffffff;
}

.seq-pill.is-active {
  border-color: rgba(74, 222, 128, 0.55);
  background: rgba(22, 52, 36, 0.65);
  color: #ffffff;
}

.seq-pill-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.seq-clock {
  color: #8cf5c0;
  font-variant-numeric: tabular-nums;
}

.seq-controls {
  display: inline-flex;
  gap: 5px;
}

.seq-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 26px;
  padding: 0 10px;
  border-radius: 5px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: #1b1d22;
  color: #f4f2ee;
  font-family: var(--font-mono);
  font-size: 10px;
  cursor: pointer;
}

.seq-btn--play {
  border-color: rgba(74, 222, 128, 0.5);
  background: rgba(34, 197, 94, 0.18);
  color: #d8fce8;
}

.seq-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

/* Sequence Dot-Matrix Stage */
.seq-arena-scroll {
  overflow-x: auto;
}

.seq-arena {
  position: relative;
  min-width: 1120px;
  background-color: #16171a;
  background-image: radial-gradient(rgba(255, 255, 255, 0.12) 1.15px, transparent 1.15px);
  background-size: 28px 28px;
  user-select: none;
}

.seq-lifeline-headers {
  position: absolute;
  top: 14px;
  left: 0;
  right: 0;
  height: 54px;
  z-index: 2;
  pointer-events: none;
}

.lf-header {
  position: absolute;
  top: 0;
  width: 168px;
  transform: translateX(-50%);
  padding: 8px 10px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.15);
  background: #1b1d22;
  text-align: center;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.35);
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}

.lf-header.is-involved {
  border-color: #22c55e;
  box-shadow: 0 0 20px rgba(34, 197, 94, 0.28);
}

.lf-header.is-offline.is-involved {
  border-color: #38bdf8;
  box-shadow: 0 0 20px rgba(56, 189, 248, 0.28);
}

.lf-header.is-review.is-involved {
  border-color: #fbbf24;
  box-shadow: 0 0 20px rgba(245, 158, 11, 0.32);
}

.lf-port {
  position: absolute;
  left: 50%;
  bottom: -4px;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #22c55e;
  transform: translateX(-50%);
}

.lf-header.is-offline .lf-port { background: #38bdf8; }
.lf-header.is-review .lf-port { background: #fbbf24; }

.lf-header strong {
  display: block;
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: #ffffff;
  margin-bottom: 2px;
}

.lf-header small {
  display: block;
  font-family: var(--font-mono);
  font-size: 9px;
  color: rgba(244, 242, 238, 0.5);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.seq-svg {
  width: 100%;
  height: 100%;
  display: block;
}

.seq-event-group {
  cursor: pointer;
  transition: opacity 0.2s ease;
}

.seq-event-group.is-future {
  opacity: 0.16;
}

.seq-msg-text {
  font-family: var(--font-mono);
  font-size: 10px;
  fill: #f4f2ee;
}

.seq-time-margin {
  font-family: var(--font-mono);
  font-size: 9.5px;
  fill: rgba(140, 245, 192, 0.62);
}

.seq-hud-bottom {
  position: absolute;
  left: 14px;
  right: 14px;
  bottom: 10px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  pointer-events: none;
}

.seq-badge {
  padding: 4px 10px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(15, 17, 21, 0.88);
  color: rgba(244, 242, 238, 0.82);
  font-family: var(--font-mono);
  font-size: 10px;
}

.seq-hint {
  font-family: var(--font-mono);
  font-size: 10px;
  color: rgba(244, 242, 238, 0.45);
}

/* Bottom Wire Payload Inspector */
.seq-inspector {
  padding: 14px 18px 16px;
  background: #111317;
  border-top: 1px solid rgba(255, 255, 255, 0.09);
}

.seq-inspector__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 6px;
}

.seq-inspector__left {
  display: flex;
  align-items: center;
  gap: 9px;
}

.seq-step-chip {
  padding: 2px 8px;
  border-radius: 5px;
  background: rgba(34, 197, 94, 0.18);
  border: 1px solid rgba(74, 222, 128, 0.45);
  color: #8cf5c0;
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 700;
}

.seq-inspector__left strong {
  font-size: 13.5px;
  color: #ffffff;
}

.seq-inspector__meta {
  display: flex;
  align-items: center;
  gap: 8px;
  font-family: var(--font-mono);
  font-size: 11px;
  color: rgba(244, 242, 238, 0.65);
}

.seq-lat-pill {
  color: #4ade80;
  font-weight: 600;
}

.seq-inspector__desc {
  font-size: 12.5px;
  line-height: 1.55;
  color: rgba(244, 242, 238, 0.72);
  margin-bottom: 9px;
}

.seq-inspector__payload {
  margin: 0;
  padding: 9px 12px;
  border-radius: 7px;
  background: #0c0e12;
  border: 1px solid rgba(255, 255, 255, 0.08);
  color: #8cf5c0;
  font-family: var(--font-mono);
  font-size: 11px;
  overflow-x: auto;
}
</style>
