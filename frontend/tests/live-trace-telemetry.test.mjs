import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'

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
  let resolve
  const promise = new Promise(done => { resolve = done })
  return { promise, resolve }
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
    crypto, AbortController, performance, emit() {}, seekVideo: seconds => seeks.push(seconds),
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
  for (const name of ['liveDraft', 'liveBusy', 'liveError', 'liveElapsed', 'liveQuestion', 'liveResult', 'liveTrace',
    'liveStageIdx', 'lastSeekedReviewKey', 'bypassedModuleInfo', 'inspectedStepIndex', 'selectedFilmId', 'currentFilm',
    'playbackDigest', 'currentTime', 'videoDuration', 'displayedSteps', 'autoSeekVideo', 'displayedReviewWindows', 'runMode']) {
    context[name] = { value: null }
  }
  context.runMode.value = 'live'
  context.selectedFilmId.value = 'film-a'
  context.currentFilm.value = { quickQuestions: [] }
  context.autoSeekVideo.value = true
  context.displayedReviewWindows.value = []
  context.displayedSteps.value = [{ moduleId: 'Q8' }]
  vm.runInNewContext('let liveController, liveTracePoller, firstTraceTimer, liveTicker, pendingSeek; ' +
    source.slice(source.indexOf('function stopLivePolling()'), source.indexOf('watch(playbackUrl, () =>')), context)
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
