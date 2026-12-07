<template>
  <section id="lab-thesis-blueprint" class="bp-section" aria-labelledby="bp-heading">
    <div class="sec-wrap">
      <!-- Section Header + Morphing Pill View Switcher -->
      <div class="bp-head">
        <div>
          <p class="bp-eyebrow">02 // INTERACTIVE SIGNAL DATAFLOW &amp; RUNTIME SEQUENCE</p>
          <h2 id="bp-heading">交互式信号数据流图与全链路时序推演台</h2>
          <p class="bp-lead">
            采用主站同源的 <code>SIGNAL WIRE</code> 三次贝塞尔曲线与光脉冲引擎：上方可自由拖拽节点、平移画布并双击钻取 13 个子系统的内部控制流；下方按真实毫秒时轴推演六大服务生命线的请求、SQL 检索与多模态核验交互。
          </p>
        </div>

        <div class="bp-head-right">
          <div class="bp-view-tabs" role="tablist" aria-label="架构图表视图切换">
            <button
              v-for="tab in viewTabs"
              :key="tab.id"
              type="button"
              role="tab"
              class="bp-view-tab"
              :class="{ 'is-active': viewMode === tab.id }"
              :aria-selected="viewMode === tab.id"
              @click="viewMode = tab.id"
            >
              <small>{{ tab.idx }}</small>
              <span>{{ tab.label }}</span>
            </button>
          </div>

          <button type="button" class="bp-orig-btn" @click="$emit('open-diagram', 'full')">
            <i class="fa-solid fa-expand"></i>
            <span>对照论文原图</span>
          </button>
        </div>
      </div>

      <div class="bp-canvases">
        <!-- Engine 01: Interactive S-Curve Bezier Signal-Wire Dataflow Graph -->
        <div v-show="viewMode === 'both' || viewMode === 'dataflow'" class="bp-block">
          <div class="bp-subhead">
            <span class="bp-subhead__tag">DIAGRAM A // SPATIAL DATAFLOW &amp; SUB-FLOWCHART</span>
            <h3>13 模块可拖拽贝塞尔信号流图（支持双击节点钻取内部流程）</h3>
          </div>
          <SignalWireDataflowGraph
            :active-node-id="activeNodeId"
            :focused-node-request="focusedNodeRequest"
          />
        </div>

        <!-- Engine 02: Interactive 6-Lifeline Runtime Sequence Diagram -->
        <div v-show="viewMode === 'both' || viewMode === 'sequence'" class="bp-block">
          <div class="bp-subhead">
            <span class="bp-subhead__tag">DIAGRAM B // RUNTIME LIFELINES &amp; WIRE PROTOCOL</span>
            <h3>六大运行时生命线交互时序图（支持四类场景动态推演与载荷检视）</h3>
          </div>
          <InteractiveSequenceDiagram />
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import SignalWireDataflowGraph from './SignalWireDataflowGraph.vue'
import InteractiveSequenceDiagram from './InteractiveSequenceDiagram.vue'

defineProps({
  activeNodeId: { type: String, default: 'Q3' },
  focusedNodeRequest: { type: String, default: '' }
})

defineEmits(['open-diagram'])

const viewMode = ref('both')
const viewTabs = [
  { id: 'both', idx: '01', label: '数据流 + 时序双图全景' },
  { id: 'dataflow', idx: '02', label: '仅看信号数据流图' },
  { id: 'sequence', idx: '03', label: '仅看交互时序图' }
]
</script>

<style scoped>
.bp-section {
  scroll-margin-top: 78px;
  padding: 52px 24px 58px;
  background: #111318;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.bp-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  flex-wrap: wrap;
  margin-bottom: 28px;
}

.bp-eyebrow {
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0.14em;
  color: #8cf5c0;
  margin-bottom: 8px;
}

.bp-head h2 {
  font-family: var(--font-display);
  font-size: clamp(22px, 2.2vw, 30px);
  font-weight: 650;
  color: #f6f5f1;
  margin-bottom: 8px;
}

.bp-lead {
  font-size: 13.5px;
  line-height: 1.65;
  color: rgba(244, 242, 238, 0.64);
  max-width: 72ch;
}

.bp-lead code {
  font-family: var(--font-mono);
  font-size: 11.5px;
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(34, 197, 94, 0.14);
  color: #8cf5c0;
}

.bp-head-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.bp-view-tabs {
  display: inline-flex;
  padding: 4px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: #16181e;
  gap: 4px;
}

.bp-view-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 13px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: rgba(244, 242, 238, 0.62);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.18s ease;
}

.bp-view-tab small {
  font-family: var(--font-mono);
  font-size: 10px;
  opacity: 0.7;
}

.bp-view-tab:hover {
  color: #ffffff;
}

.bp-view-tab.is-active {
  background: rgba(34, 197, 94, 0.2);
  color: #ffffff;
  box-shadow: inset 0 0 0 1px rgba(74, 222, 128, 0.45);
}

.bp-view-tab.is-active small {
  color: #4ade80;
}

.bp-orig-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 36px;
  padding: 0 14px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.15);
  background: #16181e;
  color: rgba(244, 242, 238, 0.85);
  font-family: var(--font-mono);
  font-size: 11.5px;
  cursor: pointer;
  transition: border-color 0.18s ease, color 0.18s ease;
}

.bp-orig-btn:hover {
  border-color: #4ade80;
  color: #ffffff;
}

.bp-canvases {
  display: flex;
  flex-direction: column;
  gap: 32px;
}

.bp-subhead {
  margin-bottom: 12px;
}

.bp-subhead__tag {
  display: block;
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.1em;
  color: rgba(140, 245, 192, 0.75);
  margin-bottom: 4px;
}

.bp-subhead h3 {
  font-family: var(--font-display);
  font-size: 17px;
  font-weight: 650;
  color: #f4f2ee;
}

@media (max-width: 720px) {
  .bp-section {
    padding: 36px 16px 44px;
  }
  .bp-view-tabs {
    flex-wrap: wrap;
    border-radius: 12px;
  }
}
</style>
