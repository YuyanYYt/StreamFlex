<template>
  <div class="thesis-lab-shell">
    <!-- 00: Interactive Signal Header & Section Deck -->
    <OpticalSignalHeader
      :active-node-id="activeNodeId"
      :active-section="activeSection"
      :backend-online="backendOnline"
      @navigate="scrollToZone"
      @open-diagram="openDiagramModal"
    />

    <!-- 01: Embedded Video + Real-Time Q1-Q8 Pipeline Tracer & Live 8090 Inference -->
    <LivePipelineWorkbench
      @active-module="onActiveModuleChange"
      @inspect-blueprint-node="focusBlueprintNode"
    />

    <!-- 02: Interactive SIGNAL WIRE Bezier Dataflow Graph + 6-Lifeline Sequence Diagram -->
    <ThesisArchitectureBlueprint
      :active-node-id="activeNodeId"
      :focused-node-request="focusedNodeRequest"
      @open-diagram="openDiagramModal"
    />

    <!-- 03: Multi-Stage Effectiveness & Ablation Telemetry -->
    <StageEffectivenessAnalytics />

    <!-- Smooth WebGL Boundary Seam into Main Site Footer -->
    <div class="section-boundary">
      <canvas class="boundary-canvas" data-from="#0D0F13" data-to="#16171A"></canvas>
    </div>

    <!-- High-Res Original Thesis Diagram Lightbox -->
    <ThesisDiagramModal
      :open="diagramModalOpen"
      :diagram-type="diagramModalType"
      @close="diagramModalOpen = false"
      @switch-type="(t) => (diagramModalType = t)"
    />
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import http from '@/api/http'

import OpticalSignalHeader from '@/components/lab/architecture/OpticalSignalHeader.vue'
import LivePipelineWorkbench from '@/components/lab/architecture/LivePipelineWorkbench.vue'
import ThesisArchitectureBlueprint from '@/components/lab/architecture/ThesisArchitectureBlueprint.vue'
import StageEffectivenessAnalytics from '@/components/lab/architecture/StageEffectivenessAnalytics.vue'
import ThesisDiagramModal from '@/components/lab/architecture/ThesisDiagramModal.vue'

const activeNodeId = ref('Q3')
const activeSection = ref('workbench')
const focusedNodeRequest = ref('')
const backendOnline = ref(true)

const diagramModalOpen = ref(false)
const diagramModalType = ref('full')

function onActiveModuleChange(modId) {
  if (modId) activeNodeId.value = modId
}

function focusBlueprintNode(modId) {
  focusedNodeRequest.value = ''
  requestAnimationFrame(() => {
    focusedNodeRequest.value = modId
    scrollToZone('blueprint')
  })
}

function openDiagramModal(type = 'full') {
  diagramModalType.value = type
  diagramModalOpen.value = true
}

function scrollToZone(zone) {
  activeSection.value = zone
  const map = {
    workbench: 'lab-live-workbench',
    blueprint: 'lab-thesis-blueprint',
    analytics: 'lab-stage-analytics'
  }
  const el = document.getElementById(map[zone])
  el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

async function probeBackend() {
  try {
    await http.get('/home', { timeout: 3500 })
    backendOnline.value = true
  } catch {
    backendOnline.value = false
  }
}

onMounted(() => {
  probeBackend()
})
</script>

<style>
.thesis-lab-shell {
  background: #0b0c0f;
  color: var(--paper);
}

.thesis-lab-shell :where(p, h1, h2, h3, h4, ul) {
  margin: 0;
  padding: 0;
}
</style>
