<template>
  <div class="sw-graph-card">
    <!-- Top HUD Bar (Exact StreamFlex SIGNAL WIRE Aesthetic) -->
    <div class="sw-hud-top">
      <div class="sw-hud-left">
        <span class="sw-live-dot">
          <i></i>
          {{ graphLevel === 'macro' ? 'SYSTEM DATAFLOW // 13 MODULES' : `SUBSYSTEM FLOW // ${selectedNodeId} · ${selectedModule.name}` }}
        </span>

        <button
          v-if="graphLevel === 'sub'"
          type="button"
          class="sw-back-btn"
          @click="exitSubGraph"
        >
          ← 返回 13 模块全景数据流图
        </button>

        <div v-else class="sw-path-pills" role="tablist" aria-label="信号路径过滤">
          <button
            v-for="pf in pathFilters"
            :key="pf.id"
            type="button"
            role="tab"
            class="sw-pill"
            :class="{ 'is-active': activeFilter === pf.id }"
            :aria-selected="activeFilter === pf.id"
            @click="applyFilter(pf)"
          >
            <span class="sw-pill-dot" :style="{ background: pf.color }"></span>
            {{ pf.label }}
          </button>
        </div>
      </div>

      <div class="sw-hud-right">
        <span class="sw-coord-readout">
          PAN ({{ Math.round(pan.x) }}, {{ Math.round(pan.y) }}) ·
          {{ currentNodes.length }} NODES / {{ currentEdges.length }} WIRES
        </span>
        <div class="sw-zoom-tools">
          <button type="button" class="sw-tool-btn" title="复位画布与节点位置" @click="resetLayout">RESET 复位</button>
        </div>
      </div>
    </div>

    <!-- Quick Module Switcher Strip when inside Level-1 Subsystem Flowchart -->
    <div v-if="graphLevel === 'sub'" class="sw-sub-strip">
      <span class="sw-sub-strip__label">切换子系统内部流程图：</span>
      <button
        v-for="modId in moduleOrder"
        :key="modId"
        type="button"
        class="sw-mod-chip"
        :class="[
          `sw-mod-chip--${modules[modId].tone}`,
          { 'is-active': selectedNodeId === modId }
        ]"
        @click="openSubGraph(modId)"
      >
        {{ modId }}{{ modules[modId].isValve ? '★' : '' }}
      </button>
    </div>

    <!-- Spatial Dot-Matrix Interactive Canvas -->
    <div
      ref="viewportRef"
      class="sw-viewport"
      :class="{ 'is-panning': dragState?.kind === 'pan' }"
      :style="dotGridStyle"
      @pointerdown="onViewportPointerDown"
      @pointermove="onViewportPointerMove"
      @pointerup="onViewportPointerUp"
      @pointercancel="onViewportPointerUp"
    >
      <!-- World Transform Plane -->
      <div class="sw-world" :style="worldTransformStyle">
        <!-- Subtle Zone Halo Labels in Macro Mode -->
        <template v-if="graphLevel === 'macro'">
          <div class="sw-zone-label sw-zone-label--offline" style="left: 28px; top: 14px">
            OFFLINE INDEXING &amp; GRAPH // 离线建库与原子发布 (A1–A5)
          </div>
          <div class="sw-zone-label sw-zone-label--online" style="left: 760px; top: 14px">
            ONLINE THREE-VALVES &amp; VERIFICATION // 在线检索、归属成文与核验闭环 (Q1–Q8)
          </div>
        </template>

        <!-- SVG Cubic Bezier Signal Wires + Travelling Phosphor Orbs -->
        <svg class="sw-wires-svg" width="1600" height="620" overflow="visible">
          <defs>
            <filter id="sw-orb-glow" x="-120%" y="-120%" width="340%" height="340%">
              <feGaussianBlur stdDeviation="3.8" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
            <marker id="sw-arrow-online" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
              <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="rgba(74, 222, 128, 0.72)" />
            </marker>
            <marker id="sw-arrow-offline" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
              <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="rgba(56, 189, 248, 0.72)" />
            </marker>
            <marker id="sw-arrow-review" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
              <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="rgba(251, 191, 36, 0.8)" />
            </marker>
            <marker id="sw-arrow-muted" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
              <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="rgba(255, 255, 255, 0.24)" />
            </marker>
          </defs>

          <g
            v-for="(wire, wIdx) in computedWires"
            :key="wire.key"
            class="sw-wire-group"
            :class="{ 'is-dimmed': !wire.highlighted }"
            @mouseenter="hoveredWireKey = wire.key"
            @mouseleave="hoveredWireKey = ''"
          >
            <!-- Wide invisible hit path for easy hover -->
            <path :d="wire.d" fill="none" stroke="transparent" stroke-width="14" />

            <!-- Soft outer glow when active/connected -->
            <path
              v-if="wire.emphasized"
              :d="wire.d"
              fill="none"
              :stroke="wire.glowStroke"
              stroke-width="5"
              stroke-linecap="round"
            />

            <!-- Main Cubic Bezier Signal Wire -->
            <path
              :d="wire.d"
              fill="none"
              :stroke="wire.stroke"
              :stroke-width="wire.emphasized ? 2.0 : 1.3"
              :stroke-dasharray="wire.dashed ? '5 4' : undefined"
              :marker-end="wire.marker"
              stroke-linecap="round"
            />

            <!-- Travelling Phosphor Data Packet Orb -->
            <circle
              v-if="wire.highlighted"
              :cx="orbPosition(wire, wIdx).x"
              :cy="orbPosition(wire, wIdx).y"
              :r="wire.emphasized ? 4.0 : 2.9"
              :fill="wire.orbColor"
              filter="url(#sw-orb-glow)"
            />

            <!-- Wire Label Pill (shown when emphasized or hovered) -->
            <g v-if="(wire.showLabel || hoveredWireKey === wire.key) && wire.label" :transform="`translate(${wire.midX}, ${wire.midY})`">
              <rect
                :x="-wire.labelWidth / 2"
                y="-10"
                :width="wire.labelWidth"
                height="19"
                rx="4"
                fill="rgba(14, 16, 21, 0.92)"
                :stroke="wire.stroke"
                stroke-width="0.9"
              />
              <text x="0" y="3" text-anchor="middle" class="sw-wire-label">{{ wire.label }}</text>
            </g>
          </g>
        </svg>

        <!-- Spatial Draggable Hardware Nodes with Glowing Input/Output Port Pins -->
        <div
          v-for="node in currentNodes"
          :key="node.id"
          role="button"
          tabindex="0"
          class="sw-node"
          :class="[
            `sw-node--${node.tone}`,
            {
              'is-selected': graphLevel === 'macro' ? selectedNodeId === node.id : selectedSubNodeId === node.id,
              'is-live': graphLevel === 'macro' && activeNodeId === node.id,
              'is-dimmed': !isNodeHighlighted(node.id),
              'is-decision': node.shape === 'decision',
              'is-valve': node.isValve
            }
          ]"
          :style="{
            width: `${node.w}px`,
            height: `${node.h}px`,
            transform: `translate3d(${node.x}px, ${node.y}px, 0)`
          }"
          @pointerdown.stop="onNodePointerDown($event, node)"
          @keydown.enter.space.prevent="onNodeClick(node)"
        >
          <!-- Input & Output Circular Port Sockets (Screenshot 2 Signature) -->
          <span class="sw-port sw-port--in" aria-hidden="true"></span>
          <span class="sw-port sw-port--out" aria-hidden="true"></span>

          <div class="sw-node__head">
            <span class="sw-node__code">{{ node.code }}</span>
            <span v-if="node.badge" class="sw-node__tag">{{ node.badge }}</span>
          </div>
          <strong class="sw-node__title">{{ node.title }}</strong>
          <small class="sw-node__sub">{{ node.sub }}</small>
        </div>
      </div>

      <!-- Bottom HUD Bar (Exact Screenshot 2 SIGNAL WIRE Badge Style) -->
      <div class="sw-hud-bottom">
        <div class="sw-hud-bottom__left">
          <span class="sw-footer-badge">SIGNAL WIRE // CUBIC BEZIER</span>
          <span class="sw-footer-hint">
            {{ graphLevel === 'macro' ? '按住空白处拖动平移图像 · 拖拽节点微调位置 · 双击节点展开子流程图' : '按住空白处拖动平移图像 · 点击任意步骤节点查看完整子流程说明' }}
          </span>
        </div>
        <div class="sw-hud-bottom__right">
          <button
            v-if="graphLevel === 'macro'"
            type="button"
            class="sw-drill-cta"
            @click="openSubGraph(selectedNodeId)"
          >
            展开 {{ selectedNodeId }} 内部信号流程图 ↘
          </button>
          <span class="sw-footer-badge">THREE-VALVES V3</span>
        </div>
      </div>
    </div>

    <!-- Bottom Selected Module Inspector & Mathematical Invariant Strip -->
    <div v-if="selectedModule" class="sw-inspector">
      <div class="sw-inspector__head">
        <div class="sw-inspector__title">
          <span class="sw-inspector__id" :class="`is-${selectedModule.tone}`">{{ selectedModule.id }}</span>
          <div>
            <strong>{{ selectedModule.name }}</strong>
            <small>{{ graphLevel === 'sub' && selectedSubNode?.fullText ? `当前选中步骤 [${selectedSubNode.code}]：${selectedSubNode.fullText}` : selectedModule.shortDesc }}</small>
          </div>
        </div>

        <div class="sw-inspector__actions">
          <code class="sw-code-chip">{{ selectedModule.codeFile }}</code>
          <button
            v-if="graphLevel === 'macro'"
            type="button"
            class="sw-action-btn"
            @click="openSubGraph(selectedModule.id)"
          >
            进入 {{ selectedModule.id }} 内部节点图 ↘
          </button>
          <button
            v-else
            type="button"
            class="sw-action-btn"
            @click="exitSubGraph"
          >
            ← 返回 13 模块全景图
          </button>
        </div>
      </div>

      <div class="sw-inspector__grid">
        <div class="sw-spec-card">
          <span>FORMAL INVARIANT // 核心形式化判别式</span>
          <pre><code>{{ selectedModule.formula }}</code></pre>
        </div>

        <div class="sw-spec-card">
          <span>ENGINEERING GUARANTEES // 关键工程约束</span>
          <ul>
            <li v-for="inv in selectedModule.invariants" :key="inv">{{ inv }}</li>
          </ul>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ARCHITECTURE_EDGES, ARCHITECTURE_MODULES } from './thesisArchitectureData'

const props = defineProps({
  activeNodeId: { type: String, default: 'Q3' },
  focusedNodeRequest: { type: String, default: '' }
})

const modules = ARCHITECTURE_MODULES
const moduleOrder = ['A1', 'A2', 'A3', 'A4', 'A5', 'Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'Q6', 'Q7', 'Q8']

const graphLevel = ref('macro') // 'macro' | 'sub'
const selectedNodeId = ref('Q3')
const selectedSubNodeId = ref('S1')
const activeFilter = ref('all')
const hoveredWireKey = ref('')

const viewportRef = ref(null)
const pan = reactive({ x: 18, y: 12 })
const zoom = ref(0.92)
const animClock = ref(0)
let rafId = 0

const pathFilters = [
  { id: 'all', label: '全栈信号流 (19)', color: '#4ade80', set: null, focus: 'Q3' },
  { id: 'offline', label: '离线建库流 (A1–A5)', color: '#38bdf8', set: ['A1', 'A2', 'A3', 'A4', 'A5'], focus: 'A4' },
  { id: 'direct', label: '三阀门直通流 (85%)', color: '#22c55e', set: ['Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'Q8'], focus: 'Q5' },
  { id: 'review', label: 'Q5⇄Q6 核验闭环', color: '#f59e0b', set: ['Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'Q6', 'Q8'], focus: 'Q6' },
  { id: 'fallback', label: 'Q7 后备补查流', color: '#fbbf24', set: ['Q1', 'Q5', 'Q6', 'Q7', 'Q8'], focus: 'Q7' }
]

// Strictly aligned 6-Column x 3-Row architectural matrix (Uniform w=188, h=76; exact row baselines y=64, 192, 320)
const INITIAL_MACRO_LAYOUT = {
  A1: { x: 36, y: 64, w: 188, h: 76 },
  A2: { x: 280, y: 64, w: 188, h: 76 },
  A3: { x: 280, y: 192, w: 188, h: 76 },
  A4: { x: 524, y: 64, w: 188, h: 76 },
  A5: { x: 524, y: 192, w: 188, h: 76 },
  Q1: { x: 780, y: 64, w: 188, h: 76 },
  Q2: { x: 780, y: 192, w: 188, h: 76 },
  Q3: { x: 1024, y: 64, w: 188, h: 76 },
  Q4: { x: 1024, y: 192, w: 188, h: 76 },
  Q7: { x: 1024, y: 320, w: 188, h: 76 },
  Q5: { x: 1268, y: 64, w: 188, h: 76 },
  Q8: { x: 1268, y: 192, w: 188, h: 76 },
  Q6: { x: 1268, y: 320, w: 188, h: 76 }
}

function buildMacroNodes() {
  return moduleOrder.map((id) => {
    const m = modules[id]
    const pos = INITIAL_MACRO_LAYOUT[id]
    return {
      id,
      code: id,
      badge: m.isValve ? m.valveLabel : m.keyMetric.slice(0, 14),
      title: m.name.replace(/^阀门[一二三]\s*·\s*/, ''),
      sub: m.shortDesc.split('·')[0].trim(),
      tone: m.tone,
      isValve: Boolean(m.isValve),
      shape: 'process',
      x: pos.x,
      y: pos.y,
      w: pos.w,
      h: pos.h
    }
  })
}

// Build branching spatial node-wire flowchart for any selected module (Level 1)
function buildSubGraphForModule(modId) {
  const m = modules[modId] || modules.Q3
  const rawSteps = m.steps || []
  const nodes = []
  const edges = []

  // Arrange steps with genuine branching for 'branch' items so decision gates fan out gracefully!
  let colX = 56
  let prevMainId = null
  let lastDecisionId = null
  const branchGroup = []

  const flushBranches = (targetId) => {
    if (!branchGroup.length) return
    branchGroup.forEach((bId) => {
      if (targetId) {
        edges.push({ from: bId, to: targetId, label: '汇入', kind: m.tone })
      }
    })
    branchGroup.length = 0
  }

  let branchYIndex = 0
  rawSteps.forEach((st, idx) => {
    const id = `${modId}-S${idx + 1}`
    if (st.type === 'branch') {
      const yOffsets = [78, 198, 318]
      const by = yOffsets[branchYIndex % yOffsets.length]
      branchYIndex += 1
      nodes.push({
        id,
        code: st.label || `B${branchYIndex}`,
        badge: 'BRANCH',
        title: st.text.slice(0, 18) + (st.text.length > 18 ? '…' : ''),
        sub: st.text.slice(18, 42) + (st.text.length > 42 ? '…' : '') || '条件分支路径',
        fullText: st.text,
        tone: m.tone === 'review' ? 'review' : m.tone,
        isValve: false,
        shape: 'branch',
        x: colX,
        y: by,
        w: 224,
        h: 78
      })
      if (lastDecisionId) {
        edges.push({
          from: lastDecisionId,
          to: id,
          label: st.label || '条件命中',
          kind: m.tone === 'review' ? 'review' : m.tone
        })
      }
      branchGroup.push(id)
    } else {
      if (branchGroup.length) {
        colX += 280
      }
      branchYIndex = 0
      const isDec = st.type === 'decision'
      const yPos = 198
      nodes.push({
        id,
        code: isDec ? '◆ GATE' : `STEP 0${idx + 1}`,
        badge: isDec ? 'DECISION' : (st.type === 'io' ? 'I/O PORT' : 'TRANSFORM'),
        title: st.text.slice(0, 18) + (st.text.length > 18 ? '…' : ''),
        sub: (st.text.length > 18 ? st.text.slice(18, 44) + (st.text.length > 44 ? '…' : '') : '') || m.codeFile,
        fullText: st.text,
        tone: isDec ? 'review' : m.tone,
        isValve: false,
        shape: isDec ? 'decision' : 'process',
        x: colX,
        y: yPos,
        w: 224,
        h: 78
      })

      if (branchGroup.length) {
        flushBranches(id)
      } else if (prevMainId) {
        edges.push({
          from: prevMainId,
          to: id,
          label: isDec ? '送入判别' : '信号流转',
          kind: m.tone
        })
      }

      prevMainId = id
      if (isDec) lastDecisionId = id
      colX += 276
    }
  })

  return { nodes, edges }
}

const macroNodes = ref(buildMacroNodes())
const subGraph = ref(buildSubGraphForModule('Q3'))

const currentNodes = computed(() => (
  graphLevel.value === 'macro' ? macroNodes.value : subGraph.value.nodes
))

const currentEdges = computed(() => (
  graphLevel.value === 'macro' ? ARCHITECTURE_EDGES : subGraph.value.edges
))

const selectedModule = computed(() => modules[selectedNodeId.value] || modules.Q3)
const selectedSubNode = computed(() => subGraph.value.nodes.find((n) => n.id === selectedSubNodeId.value) || null)

const filterSet = computed(() => {
  const f = pathFilters.find((p) => p.id === activeFilter.value)
  return f?.set ? new Set(f.set) : null
})

function isNodeHighlighted(nodeId) {
  if (graphLevel.value === 'sub') return true
  if (!filterSet.value) return true
  return filterSet.value.has(nodeId)
}

function fitViewportScale() {
  const el = viewportRef.value
  if (!el) return
  const w = el.clientWidth || 1280
  if (graphLevel.value === 'macro') {
    const targetZoom = Math.min(0.94, Math.max(0.76, (w - 56) / 1492))
    zoom.value = Number(targetZoom.toFixed(2))
    pan.x = Math.max(24, Math.round((w - 1492 * zoom.value) / 2))
    pan.y = 22
  } else {
    const maxRight = Math.max(...subGraph.value.nodes.map((n) => n.x + n.w), 900)
    const targetZoom = Math.min(0.95, Math.max(0.78, (w - 60) / (maxRight + 60)))
    zoom.value = Number(targetZoom.toFixed(2))
    pan.x = 28
    pan.y = 48
  }
}

function resetLayout() {
  if (graphLevel.value === 'macro') {
    macroNodes.value = buildMacroNodes()
  } else {
    subGraph.value = buildSubGraphForModule(selectedNodeId.value)
  }
  fitViewportScale()
}

function applyFilter(pf) {
  activeFilter.value = pf.id
  if (pf.focus) selectedNodeId.value = pf.focus
}

function openSubGraph(modId) {
  if (!modules[modId]) return
  selectedNodeId.value = modId
  subGraph.value = buildSubGraphForModule(modId)
  selectedSubNodeId.value = subGraph.value.nodes[0]?.id || ''
  graphLevel.value = 'sub'
  requestAnimationFrame(fitViewportScale)
}

function exitSubGraph() {
  graphLevel.value = 'macro'
  requestAnimationFrame(fitViewportScale)
}

watch(
  () => props.focusedNodeRequest,
  (val) => {
    if (val && modules[val]) {
      selectedNodeId.value = val
      graphLevel.value = 'macro'
      activeFilter.value = 'all'
    }
  }
)

// Drag & Pan interaction
const dragState = ref(null)

function onViewportPointerDown(e) {
  if (e.button !== 0 || dragState.value) return
  if (e.target.closest('button')) return
  e.currentTarget.setPointerCapture?.(e.pointerId)
  dragState.value = {
    kind: 'pan',
    pointerId: e.pointerId,
    startX: e.clientX,
    startY: e.clientY,
    origX: pan.x,
    origY: pan.y
  }
}

function onNodePointerDown(e, node) {
  if (e.button !== 0 || dragState.value) return
  viewportRef.value?.setPointerCapture?.(e.pointerId)
  dragState.value = {
    kind: 'node',
    pointerId: e.pointerId,
    node,
    startX: e.clientX,
    startY: e.clientY,
    origX: node.x,
    origY: node.y,
    moved: false
  }
}

function onViewportPointerMove(e) {
  const st = dragState.value
  if (!st || st.pointerId !== e.pointerId) return
  const dx = e.clientX - st.startX
  const dy = e.clientY - st.startY
  if (st.kind === 'pan') {
    pan.x = st.origX + dx
    pan.y = st.origY + dy
  } else if (st.kind === 'node') {
    if (Math.abs(dx) > 3 || Math.abs(dy) > 3) st.moved = true
    st.node.x = Math.round(st.origX + dx / zoom.value)
    st.node.y = Math.round(st.origY + dy / zoom.value)
  }
}

let lastNodeTap = { id: '', at: 0 }

function onViewportPointerUp(e) {
  const st = dragState.value
  if (!st || st.pointerId !== e.pointerId) return
  dragState.value = null
  if (viewportRef.value?.hasPointerCapture?.(e.pointerId)) {
    viewportRef.value.releasePointerCapture(e.pointerId)
  }
  if (e.type === 'pointerup' && st.kind === 'node' && !st.moved) {
    const now = performance.now()
    if (lastNodeTap.id === st.node.id && now - lastNodeTap.at < 340) {
      lastNodeTap = { id: '', at: 0 }
      onNodeDoubleClick(st.node)
    } else {
      lastNodeTap = { id: st.node.id, at: now }
      onNodeClick(st.node)
    }
  }
}

function onNodeClick(node) {
  if (graphLevel.value === 'macro') {
    selectedNodeId.value = node.id
  } else {
    selectedSubNodeId.value = node.id
  }
}

function onNodeDoubleClick(node) {
  if (graphLevel.value === 'macro') {
    openSubGraph(node.id)
  }
}

const dotGridStyle = computed(() => {
  const step = Math.max(18, Math.round(28 * zoom.value))
  return {
    backgroundSize: `${step}px ${step}px`,
    backgroundPosition: `${pan.x}px ${pan.y}px`
  }
})

const worldTransformStyle = computed(() => ({
  transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom.value})`
}))

// Compute Cubic Bezier curves & control points for every wire
function cubicAt(p0, p1, p2, p3, t) {
  const u = 1 - t
  return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3
}

const TONE_PALETTE = {
  offline: {
    stroke: 'rgba(56, 189, 248, 0.62)',
    emphStroke: '#38bdf8',
    glow: 'rgba(56, 189, 248, 0.2)',
    orb: '#7dd3fc',
    marker: 'url(#sw-arrow-offline)'
  },
  online: {
    stroke: 'rgba(34, 197, 94, 0.56)',
    emphStroke: '#22c55e',
    glow: 'rgba(34, 197, 94, 0.22)',
    orb: '#4ade80',
    marker: 'url(#sw-arrow-online)'
  },
  bridge: {
    stroke: 'rgba(94, 234, 212, 0.65)',
    emphStroke: '#2dd4bf',
    glow: 'rgba(45, 212, 191, 0.22)',
    orb: '#5eead4',
    marker: 'url(#sw-arrow-online)'
  },
  review: {
    stroke: 'rgba(245, 158, 11, 0.65)',
    emphStroke: '#fbbf24',
    glow: 'rgba(245, 158, 11, 0.24)',
    orb: '#fde68a',
    marker: 'url(#sw-arrow-review)'
  },
  dashed: {
    stroke: 'rgba(148, 163, 184, 0.36)',
    emphStroke: '#cbd5e1',
    glow: 'rgba(148, 163, 184, 0.15)',
    orb: '#e2e8f0',
    marker: 'url(#sw-arrow-muted)'
  }
}

const computedWires = computed(() => {
  const byId = new Map(currentNodes.value.map((n) => [n.id, n]))
  const activeSel = graphLevel.value === 'macro' ? selectedNodeId.value : selectedSubNodeId.value

  return currentEdges.value.map((edge, idx) => {
    const a = byId.get(edge.from)
    const b = byId.get(edge.to)
    if (!a || !b) return null

    const sameColumn = Math.abs(a.x - b.x) < 42
    const isBackward = b.x + 20 < a.x

    let x0, y0, x1, y1, x2, y2, x3, y3

    if (sameColumn) {
      // Connect right port of upper node to left/right port with an organic S-wave arc (never a stiff straight vertical line!)
      const goingDown = b.y >= a.y
      x0 = a.x + a.w
      y0 = a.y + a.h * 0.5
      x3 = b.x + (edge.kind === 'review' ? b.w : 0)
      y3 = b.y + b.h * 0.5
      if (edge.kind === 'review') {
        // Sweeping outer right C-arc (e.g. Q5 -> Q6)
        x1 = x0 + 68
        y1 = y0 + (goingDown ? 36 : -36)
        x2 = x3 + 68
        y2 = y3 + (goingDown ? -36 : 36)
      } else {
        // Graceful S-wave from right port around into left port
        x1 = x0 + 48
        y1 = y0 + (goingDown ? 42 : -42)
        x2 = x3 - 48
        y2 = y3 + (goingDown ? -42 : 42)
      }
    } else if (isBackward) {
      // Graceful feedback return curve (e.g. Q6 -> Q4)
      x0 = a.x
      y0 = a.y + a.h * 0.5
      x3 = b.x + b.w
      y3 = b.y + b.h * 0.5
      const span = Math.max(64, Math.abs(x0 - x3) * 0.55)
      x1 = x0 - span
      y1 = y0 - 28
      x2 = x3 + span
      y2 = y3 + 28
    } else {
      // Classic Screenshot-2 Horizontal S-Curve Bezier (right port -> left port)
      x0 = a.x + a.w
      y0 = a.y + a.h * 0.5
      x3 = b.x
      y3 = b.y + b.h * 0.5
      const dx = Math.max(54, Math.abs(x3 - x0) * 0.56)
      x1 = x0 + dx
      y1 = y0
      x2 = x3 - dx
      y2 = y3
    }

    const highlighted =
      graphLevel.value === 'sub' ||
      !filterSet.value ||
      (filterSet.value.has(edge.from) && filterSet.value.has(edge.to))

    const emphasized =
      highlighted &&
      (edge.from === activeSel ||
        edge.to === activeSel ||
        (graphLevel.value === 'macro' && (edge.from === props.activeNodeId || edge.to === props.activeNodeId)))

    const pal = TONE_PALETTE[edge.kind] || TONE_PALETTE.online
    const d = `M ${x0} ${y0} C ${x1} ${y1}, ${x2} ${y2}, ${x3} ${y3}`
    const midX = cubicAt(x0, x1, x2, x3, 0.5)
    const midY = cubicAt(y0, y1, y2, y3, 0.5)
    const label = edge.label || ''

    return {
      key: `${edge.from}->${edge.to}-${idx}`,
      d,
      pts: [x0, y0, x1, y1, x2, y2, x3, y3],
      highlighted,
      emphasized,
      dashed: edge.kind === 'dashed',
      stroke: highlighted ? (emphasized ? pal.emphStroke : pal.stroke) : 'rgba(255,255,255,0.08)',
      glowStroke: pal.glow,
      orbColor: pal.orb,
      marker: highlighted ? pal.marker : 'url(#sw-arrow-muted)',
      label,
      labelWidth: Math.max(56, label.length * 11 + 18),
      showLabel: emphasized && (edge.from === activeSel || edge.to === activeSel),
      midX,
      midY
    }
  }).filter(Boolean)
})

function orbPosition(wire, idx) {
  const [x0, y0, x1, y1, x2, y2, x3, y3] = wire.pts
  const speed = wire.emphasized ? 0.44 : 0.26
  const t = (animClock.value * speed + idx * 0.17) % 1
  return {
    x: cubicAt(x0, x1, x2, x3, t),
    y: cubicAt(y0, y1, y2, y3, t)
  }
}

onMounted(() => {
  fitViewportScale()
  window.addEventListener('resize', fitViewportScale)
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)')
  const loop = (now) => {
    animClock.value = now * 0.001
    if (!reduce.matches) {
      rafId = requestAnimationFrame(loop)
    }
  }
  rafId = requestAnimationFrame(loop)
})

onBeforeUnmount(() => {
  cancelAnimationFrame(rafId)
  window.removeEventListener('resize', fitViewportScale)
})
</script>

<style scoped>
.sw-graph-card {
  border-radius: 14px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  background: #16171a;
  overflow: hidden;
  box-shadow: 0 26px 68px rgba(0, 0, 0, 0.5);
}

/* Top HUD */
.sw-hud-top {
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
  letter-spacing: 0.06em;
}

.sw-hud-left,
.sw-hud-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.sw-live-dot {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: #22c55e;
  font-weight: 600;
}

.sw-live-dot i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #22c55e;
  box-shadow: 0 0 10px #22c55e;
}

.sw-back-btn {
  height: 26px;
  padding: 0 10px;
  border-radius: 5px;
  border: 1px solid rgba(74, 222, 128, 0.48);
  background: rgba(22, 52, 36, 0.55);
  color: #d8fce8;
  font-family: var(--font-mono);
  font-size: 10.5px;
  cursor: pointer;
}

.sw-path-pills {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-wrap: wrap;
}

.sw-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 25px;
  padding: 0 9px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: #1b1d22;
  color: rgba(244, 242, 238, 0.65);
  font-family: var(--font-mono);
  font-size: 10px;
  cursor: pointer;
  transition: all 0.16s ease;
}

.sw-pill:hover {
  color: #ffffff;
  border-color: rgba(255, 255, 255, 0.25);
}

.sw-pill.is-active {
  border-color: rgba(74, 222, 128, 0.55);
  background: rgba(22, 52, 36, 0.65);
  color: #ffffff;
}

.sw-pill-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.sw-coord-readout {
  color: rgba(244, 242, 238, 0.62);
  font-variant-numeric: tabular-nums;
}

.sw-zoom-tools {
  display: inline-flex;
  gap: 4px;
}

.sw-tool-btn {
  height: 25px;
  padding: 0 8px;
  border-radius: 5px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: #1b1d22;
  color: #f4f2ee;
  font-family: var(--font-mono);
  font-size: 10px;
  cursor: pointer;
}

.sw-tool-btn:hover {
  border-color: #22c55e;
  color: #8cf5c0;
}

/* Sub-graph module strip */
.sw-sub-strip {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  padding: 8px 16px;
  background: #121418;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}

.sw-sub-strip__label {
  font-family: var(--font-mono);
  font-size: 10px;
  color: rgba(244, 242, 238, 0.5);
  margin-right: 4px;
}

.sw-mod-chip {
  height: 24px;
  padding: 0 8px;
  border-radius: 4px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: #1b1d22;
  color: rgba(244, 242, 238, 0.72);
  font-family: var(--font-mono);
  font-size: 10px;
  cursor: pointer;
}

.sw-mod-chip--offline.is-active { border-color: #38bdf8; background: rgba(14, 48, 72, 0.65); color: #e0f2fe; }
.sw-mod-chip--online.is-active { border-color: #22c55e; background: rgba(20, 52, 34, 0.65); color: #dcfce7; }
.sw-mod-chip--review.is-active { border-color: #fbbf24; background: rgba(62, 40, 10, 0.65); color: #fef3c7; }

/* Spatial Dot-Matrix Viewport */
.sw-viewport {
  position: relative;
  height: 516px;
  background-color: #16171a;
  background-image: radial-gradient(rgba(255, 255, 255, 0.13) 1.15px, transparent 1.15px);
  overflow: hidden;
  cursor: grab;
  user-select: none;
  touch-action: pan-y;
}

.sw-viewport.is-panning {
  cursor: grabbing;
}

.sw-world {
  position: absolute;
  left: 0;
  top: 0;
  width: 1540px;
  height: 540px;
  transform-origin: 0 0;
  will-change: transform;
}

.sw-zone-label {
  position: absolute;
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.1em;
  padding: 3px 9px;
  border-radius: 4px;
  white-space: nowrap;
  pointer-events: none;
}

.sw-zone-label--offline {
  color: rgba(125, 211, 252, 0.78);
  border-left: 2px solid #38bdf8;
  background: rgba(14, 36, 54, 0.35);
}

.sw-zone-label--online {
  color: rgba(134, 239, 172, 0.82);
  border-left: 2px solid #22c55e;
  background: rgba(16, 44, 28, 0.35);
}

.sw-wires-svg {
  position: absolute;
  left: 0;
  top: 0;
  pointer-events: visibleStroke;
}

.sw-wire-group {
  transition: opacity 0.2s ease;
}

.sw-wire-group.is-dimmed {
  opacity: 0.18;
}

.sw-wire-label {
  font-family: var(--font-mono);
  font-size: 9.5px;
  fill: #e2f8ec;
  pointer-events: none;
}

/* Spatial Hardware Node Cards */
.sw-node {
  position: absolute;
  left: 0;
  top: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 3px;
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: #1b1d22;
  color: #f4f2ee;
  cursor: grab;
  box-shadow: 0 10px 26px rgba(0, 0, 0, 0.38);
  transition: border-color 0.18s ease, background 0.18s ease, box-shadow 0.18s ease, opacity 0.2s ease;
}

.sw-node:active {
  cursor: grabbing;
}

.sw-node.is-dimmed {
  opacity: 0.26;
}

.sw-node--offline {
  border-color: rgba(56, 189, 248, 0.34);
}
.sw-node--offline:hover,
.sw-node--offline.is-selected {
  background: #21252d;
  border-color: #38bdf8;
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.45), 0 0 20px rgba(56, 189, 248, 0.22);
}

.sw-node--online {
  border-color: rgba(34, 197, 94, 0.38);
}
.sw-node--online:hover,
.sw-node--online.is-selected {
  background: #21262c;
  border-color: #22c55e;
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.45), 0 0 20px rgba(34, 197, 94, 0.24);
}

.sw-node--review {
  border-color: rgba(245, 158, 11, 0.45);
  background: linear-gradient(160deg, rgba(46, 31, 12, 0.45), #1b1d22);
}
.sw-node--review:hover,
.sw-node--review.is-selected {
  border-color: #fbbf24;
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.45), 0 0 22px rgba(245, 158, 11, 0.28);
}

.sw-node.is-live {
  box-shadow: 0 0 0 1.5px #4ade80, 0 0 28px rgba(34, 197, 94, 0.42);
}

/* Circular Input/Output Port Sockets */
.sw-port {
  position: absolute;
  top: 50%;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #22c55e;
  box-shadow: 0 0 8px rgba(34, 197, 94, 0.8);
  transform: translateY(-50%);
  pointer-events: none;
}

.sw-node--offline .sw-port {
  background: #38bdf8;
  box-shadow: 0 0 8px rgba(56, 189, 248, 0.8);
}

.sw-node--review .sw-port {
  background: #fbbf24;
  box-shadow: 0 0 8px rgba(251, 191, 36, 0.8);
}

.sw-port--in { left: -4px; }
.sw-port--out { right: -4px; }

.sw-node__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.sw-node__code {
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: #8cf5c0;
}

.sw-node--offline .sw-node__code { color: #7dd3fc; }
.sw-node--review .sw-node__code { color: #fde68a; }

.sw-node__tag {
  font-family: var(--font-mono);
  font-size: 8.5px;
  padding: 1px 5px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.07);
  color: rgba(244, 242, 238, 0.62);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sw-node.is-valve .sw-node__tag {
  background: rgba(34, 197, 94, 0.2);
  color: #bbf7d0;
  border: 1px solid rgba(74, 222, 128, 0.35);
}

.sw-node__title {
  font-size: 12.5px;
  font-weight: 650;
  color: #ffffff;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sw-node__sub {
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: rgba(244, 242, 238, 0.5);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Bottom HUD */
.sw-hud-bottom {
  position: absolute;
  left: 14px;
  right: 14px;
  bottom: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  pointer-events: none;
}

.sw-hud-bottom__left,
.sw-hud-bottom__right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.sw-footer-badge {
  padding: 4px 10px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(15, 17, 21, 0.88);
  color: rgba(244, 242, 238, 0.82);
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.06em;
}

.sw-footer-hint {
  font-family: var(--font-mono);
  font-size: 10px;
  color: rgba(244, 242, 238, 0.45);
}

.sw-drill-cta {
  pointer-events: auto;
  height: 26px;
  padding: 0 11px;
  border-radius: 6px;
  border: 1px solid rgba(74, 222, 128, 0.5);
  background: rgba(20, 50, 34, 0.85);
  color: #d8fce8;
  font-family: var(--font-mono);
  font-size: 10.5px;
  cursor: pointer;
}

.sw-drill-cta:hover {
  background: rgba(34, 197, 94, 0.35);
}

/* Bottom Compact Inspector */
.sw-inspector {
  padding: 15px 18px 18px;
  background: #111317;
  border-top: 1px solid rgba(255, 255, 255, 0.09);
}

.sw-inspector__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.sw-inspector__title {
  display: flex;
  align-items: center;
  gap: 11px;
}

.sw-inspector__id {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: 8px;
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 700;
  border: 1px solid rgba(74, 222, 128, 0.45);
  background: rgba(20, 48, 33, 0.5);
  color: #bbf7d0;
}

.sw-inspector__id.is-offline {
  border-color: rgba(56, 189, 248, 0.45);
  background: rgba(14, 42, 62, 0.5);
  color: #bae6fd;
}

.sw-inspector__id.is-review {
  border-color: rgba(251, 191, 36, 0.5);
  background: rgba(56, 36, 10, 0.5);
  color: #fde68a;
}

.sw-inspector__title strong {
  display: block;
  font-size: 15px;
  color: #ffffff;
  margin-bottom: 2px;
}

.sw-inspector__title small {
  font-size: 12px;
  color: rgba(244, 242, 238, 0.6);
}

.sw-inspector__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.sw-code-chip {
  padding: 5px 10px;
  border-radius: 6px;
  background: #181b22;
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: #8cf5c0;
  font-family: var(--font-mono);
  font-size: 11px;
}

.sw-action-btn {
  height: 30px;
  padding: 0 12px;
  border-radius: 6px;
  border: 1px solid rgba(74, 222, 128, 0.45);
  background: rgba(34, 197, 94, 0.16);
  color: #d8fce8;
  font-family: var(--font-mono);
  font-size: 11px;
  cursor: pointer;
}

.sw-inspector__grid {
  display: grid;
  grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr);
  gap: 14px;
}

.sw-spec-card {
  padding: 11px 13px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: #161920;
}

.sw-spec-card span {
  display: block;
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.06em;
  color: rgba(244, 242, 238, 0.48);
  margin-bottom: 7px;
}

.sw-spec-card pre {
  margin: 0;
  padding: 8px 10px;
  border-radius: 6px;
  background: #0d0f13;
  border: 1px solid rgba(255, 255, 255, 0.07);
  color: #8cf5c0;
  font-family: var(--font-mono);
  font-size: 11.5px;
  overflow-x: auto;
}

.sw-spec-card ul {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.sw-spec-card li {
  position: relative;
  padding-left: 14px;
  font-size: 12px;
  line-height: 1.5;
  color: rgba(244, 242, 238, 0.8);
}

.sw-spec-card li::before {
  content: '●';
  position: absolute;
  left: 0;
  top: 0;
  font-size: 8px;
  color: #22c55e;
}

@media (max-width: 980px) {
  .sw-inspector__grid {
    grid-template-columns: 1fr;
  }
  .sw-footer-hint {
    display: none;
  }
}
</style>
