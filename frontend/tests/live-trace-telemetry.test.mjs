import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'
import { computed, reactive, ref, shallowRef } from 'vue'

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

function pending() {
  let resolve, reject
  const promise = new Promise((done, fail) => { resolve = done; reject = fail })
  return { promise, resolve, reject }
}

function workbench() {
  const source = fs.readFileSync(new URL('../src/components/lab/architecture/LivePipelineWorkbench.vue', import.meta.url), 'utf8')
  const timers = new Map()
  const chats = []
  const polls = []
  const seeks = []
  let timerId = 0
  const schedule = callback => { timers.set(++timerId, callback); return timerId }
  const context = {
    setInterval: schedule, clearInterval: id => timers.delete(id),
    setTimeout: schedule, clearTimeout: id => timers.delete(id),
    crypto, AbortController, performance, computed, ref, shallowRef,
    defineEmits: () => () => {}, usePlaybackAccess: () => ({ url: ref('') }),
    LAB_FILMS: ['film-a', 'film-b'].map(id => ({ id, quickQuestions: [] })),
    PRESET_TRACES: [{ filmId: 'film-a', id: 'replay' }],
    recordSeek: seconds => seeks.push(seconds),
    chatWithStoryAi(payload, signal) {
      const req = pending()
      chats.push({ payload, signal, ...req })
      return req.promise
    },
    fetchStoryLiveTrace(params, signal) {
      const req = pending()
      polls.push({ params, signal, ...req })
      return req.promise
    }
  }
  vm.runInNewContext(source.slice(source.indexOf('const emit ='), source.indexOf('watch(playbackUrl, () =>')) + `
    seekVideo = recordSeek
    switchMode('live')
    Object.assign(globalThis, { liveBusy, liveElapsed, liveResult, liveTrace, liveStageIdx,
      liveStageStarted, liveStageSeconds, liveStatus, inspectedStepIndex, displayedSteps })
  `, context)
  return { context, chats, polls, seeks, timers }
}

test('the final trace and chat use the same film and request, a direct run never seeks a review window', async () => {
  const { context, chats, polls, seeks, timers } = workbench()
  const answer = context.submitLiveQuestion('第一幕发生了什么？')
  const { traceId, mediaId } = chats[0].payload
  assert.ok(traceId)
  chats[0].resolve({ reply: 'test' })
  await new Promise(setImmediate)
  assert.equal(polls.length, 1)
  assert.deepEqual({ ...polls[0].params }, { mediaId, traceId })
  assert.equal(polls[0].signal, chats[0].signal)
  polls[0].resolve({ found: true, reviewWindows: [], activeStepIndex: 0, activeModuleId: 'Q8' })
  await answer
  assert.deepEqual(seeks, [])
  assert.equal(context.liveBusy.value, false)
  assert.equal(timers.size, 0)
})

test('switching films cancels the previous trace and late replies cannot seek or stop a new request', async () => {
  const { context, chats, polls, seeks, timers } = workbench()
  const previous = context.submitLiveQuestion('第一幕发生了什么？')
  const firstPoll = [...timers.values()].at(-1)()
  context.selectFilm('film-b')
  assert.ok(chats[0].signal.aborted && polls[0].signal.aborted)
  assert.equal(timers.size, 0)
  const next = context.submitLiveQuestion('第二幕发生了什么？')
  assert.notEqual(chats[0].payload.traceId, chats[1].payload.traceId)
  polls[0].resolve({ found: true, activeStepIndex: 4, reviewWindows: [{ key: 'old', startSeconds: 45, status: 'running' }] })
  chats[0].resolve({ reply: 'old', citations: [{ startSeconds: 45 }] })
  await Promise.all([previous, firstPoll])
  assert.deepEqual(seeks, [])
  assert.equal(context.liveResult.value, null)
  assert.equal(context.liveBusy.value, true)
  assert.ok(timers.size > 0)
  const nextPoll = [...timers.values()].at(-1)()
  polls[1].resolve({ found: true, activeStepIndex: 4, reviewWindows: [{ key: 'new', startSeconds: 87, status: 'running' }] })
  await nextPoll
  assert.deepEqual(seeks, [87])
  context.cancelLiveRequest()
  chats[1].resolve({ reply: 'cancelled' })
  await next
  assert.equal(timers.size, 0)
})

function signalGraph(props) {
  const source = fs.readFileSync(new URL('../src/components/lab/architecture/WorkbenchSignalGraph.vue', import.meta.url), 'utf8')
  return vm.runInNewContext(source.slice(source.indexOf('const props ='), source.indexOf('onMounted(() =>')) +
    '\n;({ activeStatusLabel, nodeBadgeText, nodeSubText, nodeState, wires })',
  { defineProps: () => props, defineEmits: () => () => {}, computed, reactive, ref })
}

test('idle, live, first content and cancellation are driven by snapshots, not a simulated clock', async () => {
  const { context, chats, polls, timers } = workbench()
  const graph = signalGraph({
    get steps() { return context.displayedSteps.value },
    get activeStepIndex() { return context.liveStageIdx.value },
    get liveStatus() { return context.liveStatus.value },
    get stageSeconds() { return context.liveStageSeconds.value }
  })
  assert.equal(graph.activeStatusLabel.value, '等待提问')
  assert.equal(graph.nodeBadgeText('Q1'), 'STANDBY')
  const answer = context.submitLiveQuestion('他们是怎么认识的？')
  const poll = [...timers.values()].at(-1)
  assert.match(graph.activeStatusLabel.value, /等待片源与索引就绪/)
  const first = poll()
  assert.equal(first, poll(), 'only one network poll can run at a time')
  const snapshot = stage => ({
    found: true, activeStepIndex: 4, activeModuleId: 'Q5',
    steps: ['Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'Q8'].map(moduleId => ({
      moduleId, packet: { stage: moduleId === 'Q5' ? stage : moduleId }
    }))
  })
  polls[0].resolve(snapshot('three_valves_synthesis_started'))
  await first
  const started = context.liveStageStarted.value
  assert.equal(graph.nodeSubText({ id: 'Q1' }), `首条进度 ${started.toFixed(2)}s`)
  context.liveElapsed.value = started + 18.3
  assert.equal(graph.nodeBadgeText('Q5'), '等待首字 18.3s')
  assert.equal(graph.nodeState('Q8'), 'queued')
  assert.equal(graph.wires.value.find(w => w.id === 'Q4-Q5').state, 'active')
  context.inspectedStepIndex.value = 1
  const next = poll()
  polls[1].resolve(snapshot('three_valves_first_content'))
  await next
  assert.equal(graph.nodeSubText({ id: 'Q1' }), `首条进度 ${started.toFixed(2)}s`)
  assert.equal(context.inspectedStepIndex.value, 1)
  assert.equal(graph.nodeBadgeText('Q5'), '生成中 18.3s')
  assert.equal(graph.activeStatusLabel.value, 'Q5 · 正在生成回答')
  context.cancelLiveRequest()
  chats[0].resolve({ reply: 'cancelled' })
  await answer
  assert.match(graph.activeStatusLabel.value, /已中止/)
  assert.equal(graph.nodeBadgeText('Q1'), 'STANDBY')
  assert.equal(graph.nodeBadgeText('Q5'), 'STANDBY')
  assert.equal(timers.size, 0)
})

test('trace failures are visible, recovery resumes automatically, and a finished snapshot is reused', async () => {
  const { context, chats, polls, timers } = workbench()
  const answer = context.submitLiveQuestion('第一幕发生了什么？')
  const poll = [...timers.values()].at(-1)
  const failed = poll()
  polls[0].reject(new Error('timeout'))
  await failed
  assert.match(context.liveStatus.value, /正在重试/)
  const retry = poll()
  polls[1].resolve({ found: true, finished: true, activeModuleId: 'Q8', activeStepIndex: 1,
    steps: [{ moduleId: 'Q1' }, { moduleId: 'Q8' }] })
  await retry
  assert.match(context.liveStatus.value, /接收回答/)
  chats[0].resolve({ reply: 'done' })
  await answer
  assert.equal(polls.length, 2)
  assert.equal(context.liveStatus.value, '')
  context.selectFilm('film-b')
  assert.equal(context.liveStageIdx.value, -1)
  assert.equal(context.liveStatus.value, '等待提问')
})

test('a failed question clears active nodes and permits another submission', async () => {
  const { context, chats, timers } = workbench()
  const answer = context.submitLiveQuestion('第一幕发生了什么？')
  chats[0].reject(new Error('service unavailable'))
  await answer
  assert.match(context.liveStatus.value, /请求失败/)
  assert.equal(context.liveStageIdx.value, -1)
  assert.equal(context.liveBusy.value, false)
  assert.equal(timers.size, 0)
})
