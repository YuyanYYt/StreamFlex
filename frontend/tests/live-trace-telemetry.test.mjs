import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import test from 'node:test'
import { buildLiveTraceSnapshot } from '../vite-story-trace-plugin.js'

test('LivePipelineWorkbench contains zero fixed/simulated review window heuristics', () => {
  const vueSource = fs.readFileSync(
    new URL('../src/components/lab/architecture/LivePipelineWorkbench.vue', import.meta.url),
    'utf-8'
  )
  assert.equal(vueSource.includes('currentTime.value + 12'), false, 'Must never anchor review window at currentTime + 12')
  assert.equal(vueSource.includes('liveElapsed.value >= 16.5'), false, 'Must never guess Q6 from elapsed seconds >= 16.5')
  assert.equal(vueSource.includes('Math.max(3.8, rawWidth)'), false, 'Must never inflate review band width to fixed 3.8%')
  assert.equal(vueSource.includes('span >= 9.5 && span <= 16.5'), false, 'Must never guess review citation from duration span')
})

test('buildLiveTraceSnapshot keeps reviewWindows empty and skips Q6 on slow direct runs', (t) => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'sf-trace-test-'))
  const prevEnv = process.env.STORY_DATA_DIR
  process.env.STORY_DATA_DIR = tmpRoot
  t.after(() => {
    if (prevEnv === undefined) delete process.env.STORY_DATA_DIR
    else process.env.STORY_DATA_DIR = prevEnv
    fs.rmSync(tmpRoot, { recursive: true, force: true })
  })

  const runDir = path.join(tmpRoot, 'dialogue-answers', 'aca4a17600000000', 'run-direct-slow')
  fs.mkdirSync(runDir, { recursive: true })
  fs.writeFileSync(
    path.join(runDir, 'trace.json'),
    JSON.stringify([
      { stage: 'intent', evidence: 'dialogue', scope: 'whole', attitude_change: false, seconds: 1.18 },
      { stage: 'three_valves_retrieval', seconds: 0.58, embedding_seconds: 0.44, base_rows: 1420, graph_originals: 512 },
      { stage: 'three_valves_final', seconds: 23.4, first_content_seconds: 2.31, review: 'none' }
    ])
  )
  fs.writeFileSync(
    path.join(runDir, 'viewer-result.json'),
    JSON.stringify({
      question: '谁最先想到点燃木星的方案？',
      branch: 'three_valves',
      elapsed_seconds: 25.2,
      citations: [{ id: 'C1', startSeconds: 5328, endSeconds: 5340, title: '刘启提出点燃木星' }]
    })
  )

  const snap = buildLiveTraceSnapshot({ shaPrefix: 'aca4a176', startedAtMs: 0, question: '谁最先想到点燃木星的方案？' })
  assert.equal(snap.found, true)
  assert.equal(snap.hasReview, false)
  assert.deepEqual(snap.reviewWindows, [])
  assert.equal(snap.steps.some((s) => s.moduleId === 'Q6'), false)
  assert.equal(snap.steps.some((s) => s.moduleId === 'Q7'), false)
})

test('buildLiveTraceSnapshot captures real in-flight and completed [leftMs, rightMs] Q6 windows', (t) => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'sf-trace-q6-'))
  const prevEnv = process.env.STORY_DATA_DIR
  process.env.STORY_DATA_DIR = tmpRoot
  t.after(() => {
    if (prevEnv === undefined) delete process.env.STORY_DATA_DIR
    else process.env.STORY_DATA_DIR = prevEnv
    fs.rmSync(tmpRoot, { recursive: true, force: true })
  })

  const runDir = path.join(tmpRoot, 'dialogue-answers', 'cbbc871900000000', 'run-visual-q6')
  const mediaSliceDir = path.join(runDir, 'original-media', 'E0198-446000-458000-video')
  fs.mkdirSync(mediaSliceDir, { recursive: true })
  fs.writeFileSync(
    path.join(runDir, 'trace.json'),
    JSON.stringify([
      { stage: 'intent', evidence: 'visual', scope: 'local', attitude_change: false, seconds: 1.09 },
      { stage: 'three_valves_retrieval', seconds: 0.31, embedding_seconds: 0.24, base_rows: 88, graph_originals: 12 }
    ])
  )

  // Phase 1: In-flight while Doubao Vision is inspecting 446.0s - 458.0s (07:26 - 07:38)
  const inFlight = buildLiveTraceSnapshot({ shaPrefix: 'cbbc8719', startedAtMs: 0, question: '07:32 左右，两个人是怎么拉住对方的？' })
  assert.equal(inFlight.found, true)
  assert.equal(inFlight.hasReview, true)
  assert.equal(inFlight.activeModuleId, 'Q6')
  assert.equal(inFlight.reviewWindows.length, 1)
  assert.equal(inFlight.reviewWindows[0].startSeconds, 446)
  assert.equal(inFlight.reviewWindows[0].endSeconds, 458)
  assert.equal(inFlight.reviewWindows[0].status, 'running')

  // Phase 2: Completed after source_review and final synthesis flush
  fs.writeFileSync(
    path.join(runDir, 'trace.json'),
    JSON.stringify([
      { stage: 'intent', evidence: 'visual', scope: 'local', attitude_change: false, seconds: 1.09 },
      { stage: 'three_valves_retrieval', seconds: 0.31, embedding_seconds: 0.24, base_rows: 88, graph_originals: 12 },
      { stage: 'source_review', anchor: 'E0198', ref: 'E0220', left: 446000, right: 458000, mode: 'video', seconds: 13.42, model: 'doubao-seed-2.1-lite' },
      { stage: 'three_valves_final', seconds: 11.2, first_content_seconds: 2.05, review: 'completed' }
    ])
  )
  fs.writeFileSync(
    path.join(runDir, 'viewer-result.json'),
    JSON.stringify({
      question: '07:32 左右，两个人是怎么拉住对方的？',
      branch: 'three_valves',
      elapsed_seconds: 26.1,
      citations: [{ id: 'C1', startSeconds: 446, endSeconds: 458, title: '本题已核验的原片片段' }]
    })
  )

  const done = buildLiveTraceSnapshot({ shaPrefix: 'cbbc8719', startedAtMs: 0, question: '07:32 左右，两个人是怎么拉住对方的？' })
  assert.equal(done.finished, true)
  assert.equal(done.reviewWindows.length, 1)
  assert.equal(done.reviewWindows[0].status, 'done')
  assert.equal(done.reviewWindows[0].seconds, 13.42)
  assert.equal(done.activeModuleId, 'Q8')
})
