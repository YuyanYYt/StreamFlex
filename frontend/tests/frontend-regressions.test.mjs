import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'
import { buildPayloadMessages } from '../src/utils/chat.js'
import { queueHistoryRequest } from '../src/api/history.js'

const read = (path) => fs.readFileSync(new URL(`../src/${path}`, import.meta.url), 'utf8')
const tick = () => new Promise(setImmediate)
function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}
function loadStore(path, http) {
  const source = read(path).replace(/^import .*\n/gm, '')
    .replace(/export const \w+ =/, 'globalThis.config =')
  const context = { http, queueHistoryRequest, setTimeout, clearTimeout, defineStore: (_id, config) => config }
  vm.runInNewContext(source, context)
  return Object.assign(context.config.state(), context.config.actions)
}
function functionSource(path, name) {
  const match = read(path).match(new RegExp(`(?:async )?function ${name}\\([^]*?\\n\\}`))
  assert.ok(match, `Function ${name} exists`)
  return match[0]
}

test('a failed comment retains its draft and sending an earlier draft preserves newer edits', async () => {
  const source = functionSource('views/WatchView.vue', 'submitComment')
  const errors = []
  let redirects = 0
  const store = { commentDrafts: { key: 'first' }, submitComment: async () => { throw new Error('offline') } }
  const submit = vm.runInNewContext(`(${source})`, {
    watchStore: store, route: { params: { id: 'movie' } }, commentDraftKey: { value: 'key' }, mounted: true,
    toastStore: { error: message => errors.push(message) }, goLogin: () => redirects++
  })
  await submit('first')
  assert.equal(redirects, 0)
  assert.equal(store.commentDrafts.key, 'first')
  assert.equal(errors.length, 1)
  const pending = deferred()
  store.submitComment = () => pending.promise
  const sending = submit('first')
  store.commentDrafts.key = 'second'
  pending.resolve()
  await sending
  assert.equal(store.commentDrafts.key, 'second')
  await submit('second')
  assert.equal(store.commentDrafts.key, undefined)
})
const catalogResponse = (id) => ({ data: {
  items: [{ id }], total: 1, page: 1, pageSize: 24, hasMore: false,
  availableGenres: [], availableYears: [], availableRegions: []
} })

test('a long conversation keeps complete recent exchanges plus the latest question', () => {
  const messages = Array.from({ length: 51 }, (_, i) => ({
    role: i % 2 ? 'assistant' : 'user', content: `message-${i}`
  }))
  const payload = buildPayloadMessages([{ localOnly: true, role: 'assistant', content: 'welcome' }, ...messages])
  assert.equal(payload.length, 19)
  assert.equal(payload[0].role, 'user')
  assert.equal(payload.at(-1).content, 'message-50')
  assert.equal(buildPayloadMessages([{ role: 'user', content: 'failed', failed: true }, ...messages]).length, 19)
})

test('an old catalog response cannot replace newer filters or clear their loading state', async () => {
  const requests = []
  const store = loadStore('stores/catalog.js', { get: () => { const d = deferred(); requests.push(d); return d.promise } })
  store.filters.keyword = 'old'
  const old = store.fetchCatalog()
  store.filters.keyword = 'new'
  const newer = store.fetchCatalog()
  requests[0].resolve(catalogResponse('old'))
  await old
  assert.equal(store.loading, true)
  requests[1].resolve(catalogResponse('new'))
  await newer
  assert.equal(store.items[0].id, 'new')
  assert.equal(store.loading, false)
})

test('late pagination is ignored when a new catalog search starts', async () => {
  const requests = []
  const store = loadStore('stores/catalog.js', { get: () => { const d = deferred(); requests.push(d); return d.promise } })
  store.items = [{ id: 'old-first-page' }]
  store.hasMore = true
  const append = store.fetchCatalog({ append: true })
  store.filters.keyword = 'new'
  const newer = store.fetchCatalog()
  requests[1].resolve(catalogResponse('new'))
  await newer
  requests[0].resolve(catalogResponse('old-second-page'))
  await append
  assert.deepEqual(Array.from(store.items, (item) => item.id), ['new'])
})

test('switching videos rejects late detail, comment and outline responses', async () => {
  const requests = []
  const store = loadStore('stores/watch.js', { get: (url) => {
    if (url.endsWith('/outline')) return Promise.resolve({ data: { mediaId: url.split('/')[2] } })
    const d = deferred(); requests.push({ ...d, url }); return d.promise
  } })
  const old = store.fetchMedia('A')
  const newer = store.fetchMedia('B')
  requests[2].resolve({ data: { media: { id: 'B' } } })
  requests[3].resolve({ data: [{ id: 'comment-B' }] })
  await newer
  requests[0].resolve({ data: { media: { id: 'A' } } })
  requests[1].resolve({ data: [{ id: 'comment-A' }] })
  await old
  assert.equal(store.detail.media.id, 'B')
  assert.equal(store.comments[0].id, 'comment-B')
  assert.equal(store.outline.mediaId, 'B')
  assert.equal(store.loading, false)
})

test('reset invalidates requests that finish after leaving the player', async () => {
  const pending = deferred()
  const store = loadStore('stores/watch.js', { get: () => pending.promise })
  store.activeMediaId = 'A'
  const request = store.fetchDetail('A')
  store.reset()
  pending.resolve({ data: { media: { id: 'A' } } })
  await request
  assert.equal(store.detail, null)
})

test('comment sort keeps the newest response', async () => {
  const requests = []
  const store = loadStore('stores/watch.js', { get: () => { const d = deferred(); requests.push(d); return d.promise } })
  store.activeMediaId = 'A'
  store.detail = { media: { id: 'A' } }
  const old = store.fetchComments('A')
  const newer = store.setCommentSort('A', 'hot')
  requests[1].resolve({ data: [{ id: 'hot' }] }); await newer
  requests[0].resolve({ data: [{ id: 'latest' }] }); await old
  assert.equal(store.comments[0].id, 'hot')
})

test('history saves rewinds including zero and skips duplicate positions', async () => {
  const writes = []
  const context = {
    lastRequestedSecond: { value: 300 }, selectionGeneration: 1,
    watchStore: { saveHistory: async (data) => writes.push(data) }
  }
  vm.runInNewContext(functionSource('views/WatchView.vue', 'saveProgress') + ';globalThis.save = saveProgress', context)
  const sample = { mediaId: 'A', durationSeconds: 600, session: { isCurrent: () => true } }
  await context.save({ ...sample, progressSeconds: 100 })
  await context.save({ ...sample, progressSeconds: 100 })
  await context.save({ ...sample, progressSeconds: 0 })
  assert.deepEqual(writes.map((item) => item.progressSeconds), [100, 0])
})

test('history requests are serialized and a failed old write does not block a newer seek', async () => {
  const requests = []
  const store = loadStore('stores/watch.js', { post: (_url, data) => {
    const d = deferred(); requests.push({ ...d, data }); return d.promise
  } })
  const session = { isCurrent: () => true }
  const old = store.saveHistory({ mediaId: 'A', progressSeconds: 300 }, session).catch(() => {})
  const newer = store.saveHistory({ mediaId: 'A', progressSeconds: 100 }, session)
  await tick()
  assert.equal(requests.length, 1)
  assert.equal(store.savingHistory, true)
  requests[0].reject(new Error('temporary error'))
  await old; await tick()
  assert.equal(requests[1].data.progressSeconds, 100)
  requests[1].resolve({})
  await newer
  assert.equal(store.savingHistory, false)
})

test('a completed upload cannot overwrite a different editor context', async () => {
  const pending = deferred()
  const context = {
    form: { title: 'A', videoUrl: 'a.mp4' }, editorGeneration: 1, editorController: new AbortController(),
    editorBusy: { value: false }, videoPending: { value: false }, videoUploadInfo: { value: null },
    validateVideoFile: () => {}, readVideoMetadata: async () => ({}),
    adminStore: { uploadVideo: () => pending.promise }, applyAiMetadata: () => [],
    toastStore: { success: () => {}, error: () => {} }
  }
  vm.runInNewContext(functionSource('components/admin/AdminUploadsPanel.vue', 'uploadVideo') + ';globalThis.upload = uploadVideo', context)
  const upload = context.upload({ target: { files: [{}], value: '' } })
  await tick()
  context.editorGeneration += 1
  context.videoPending.value = true // A new upload has already started in B.
  context.form = { title: 'B', videoUrl: 'b.mp4' }
  pending.resolve({ url: 'new-a.mp4' })
  await upload
  assert.equal(context.form.videoUrl, 'b.mp4')
  assert.equal(context.videoUploadInfo.value, null)
  assert.equal(context.videoPending.value, true)
})

test('publishing cannot bypass an active upload by submitting the form', async () => {
  const context = { editorBusy: { value: true } }
  vm.runInNewContext(functionSource('components/admin/AdminUploadsPanel.vue', 'saveMedia') + ';globalThis.save = saveMedia', context)
  await context.save({ submitter: { value: 'publish' } })
})

test('moderation and analytics only accept the current result and loading state', async () => {
  for (const [method, field, busy] of [['fetchComments', 'commentsPage', 'commentsLoading'],
    ['fetchMediaAnalytics', 'mediaAnalytics', 'mediaAnalyticsLoading']]) {
    const requests = []
    const store = loadStore('stores/admin.js', { get() {
      const req = deferred()
      requests.push(req)
      return req.promise
    } })
    const previous = store[method]('A')
    const next = store[method]('B')
    requests[0].resolve({ data: 'A' })
    await previous
    assert.equal(store[busy], true)
    assert.notEqual(store[field], 'A')
    requests[1].resolve({ data: 'B' })
    await next
    assert.equal(store[field], 'B')
    assert.equal(store[busy], false)
  }
})

test('aborting a pending index observer immediately stops the delay and the next GET', async () => {
  let reads = 0
  const store = loadStore('stores/admin.js', { get: () => { reads++ } })
  const controller = new AbortController()
  const pending = store.waitForIndexJob('job', () => {}, controller.signal)
  controller.abort()
  await assert.rejects(pending, { name: 'AbortError' })
  assert.equal(reads, 0)
})

test('views and completions coalesce per film while independent films can progress', async () => {
  for (const method of ['trackView', 'trackCompletion']) {
    const requests = []
    const store = loadStore('stores/watch.js', { post(url) {
      const req = deferred()
      requests.push({ ...req, url })
      return req.promise
    } })
    const results = [store[method]('A'), store[method]('A'), store[method]('B')]
    assert.equal(requests.length, 2)
    requests[1].resolve({ data: 'B' })
    requests[0].resolve({ data: 'A' })
    assert.deepEqual(await Promise.all(results), ['A', 'A', 'B'])
  }
})

test('comment failures retain a playable detail and expose a separately retryable error', async () => {
  let unavailable = true
  const store = loadStore('stores/watch.js', { get: async url => {
    if (url.endsWith('/comments') && unavailable) throw new Error('offline')
    return { data: url.endsWith('/comments') ? [{ id: 'comment' }] : { media: { id: 'A' } } }
  } })
  await store.fetchMedia('A')
  assert.equal(store.detail.media.id, 'A')
  assert.ok(store.commentsError)
  unavailable = false
  await store.fetchComments('A')
  assert.equal(store.commentsError, '')
  assert.equal(store.comments[0].id, 'comment')
})

test('missing duration metadata cannot create a duration label or history write', () => {
  const format = vm.runInNewContext('(' + functionSource('components/admin/AdminUploadsPanel.vue', 'formatDuration') + ')')
  assert.equal(format(Infinity), '')
  assert.equal(format(NaN), '')
  assert.equal(format(3630), '1:00:30')
  const handle = vm.runInNewContext('(' + functionSource('views/WatchView.vue', 'handleProgress') + ')', {
    authStore: { isAuthenticated: true }, watchStore: { detail: { media: { id: 'A' } } }
  })
  handle({ target: { duration: Infinity, currentTime: 1 } })
  handle({ target: { duration: 1000, currentTime: NaN } })
})

test('returning to a running rebuild observes its job without a second submission', async () => {
  for (const stage of ['CANCELLING', 'RECONCILING', 'CATALOG']) {
    const active = { jobId: 'original', status: 'RUNNING', stage, progress: 80 }
    let posts = 0
    const store = loadStore('stores/admin.js', {
      get: async () => ({ data: active }),
      post: async () => { posts++; throw new Error('unexpected submission') }
    })
    store.waitForIndexJob = async (id, update) => {
      assert.equal(id, 'original')
      update(active)
      assert.equal(store.reindexJobs.m.stage, stage)
      return { ...active, status: 'READY' }
    }
    assert.equal((await store.reindexKnowledge('m')).jobId, 'original')
    assert.equal(posts, 0)
    assert.equal(store.reindexJobs.m, undefined)
  }
})

test('stopping and reconciliation take precedence over the original polling error', () => {
  const format = vm.runInNewContext('(' + functionSource('components/admin/AdminUploadsPanel.vue', 'formatIndexProgress') + ')',
    { INDEX_STAGE_LABELS: { CANCELLING: '正在停止解析', RECONCILING: '正在核对任务状态' } })
  const job = { status: 'RUNNING', error: 'lost', message: 'previous', progress: 73 }
  assert.equal(format({ ...job, stage: 'CANCELLING' }), '正在停止解析 · 73%')
  assert.equal(format({ ...job, stage: 'RECONCILING' }), '正在核对任务状态 · 73%')
  assert.equal(format({ ...job, status: 'FAILED' }), 'lost')
})

test('leaving the editor retains an upload ID and resumption only observes that job', async () => {
  const store = loadStore('stores/admin.js', {})
  store.pendingUploadId = 'j'
  store.clearVideoIndexJob()
  assert.equal(store.pendingUploadId, 'j')
  store.waitForIndexJob = async id => ({ jobId: id, status: 'READY', upload: { url: 'stored' } })
  assert.equal((await store.resumeUpload('j')).url, 'stored')
  assert.equal(store.pendingUploadId, null)
})
