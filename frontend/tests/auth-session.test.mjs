import assert from 'node:assert/strict'
import test from 'node:test'
import fs from 'node:fs'
import vm from 'node:vm'
import { computed, effectScope, reactive, ref, watch } from 'vue'
import { useRealtimeStore } from '../src/stores/realtime.js'
import { createPinia, setActivePinia } from 'pinia'
import http from '../src/api/http.js'
import { useAuthStore } from '../src/stores/auth.js'
import { useWatchStore } from '../src/stores/watch.js'
import { useProfileStore } from '../src/stores/profile.js'
import { USER_TOKEN_STORAGE_KEY, clearToken, loginRedirect, readToken, resolveAuthAudience, writeToken } from '../src/utils/auth-session.js'

function browserSession(t) {
  const storage = new Map()
  const globals = ['window', 'localStorage'].map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)])
  const adapter = http.defaults.adapter
  const browser = Object.assign(new EventTarget(), { location: { pathname: '/Flex/admin' } })
  Object.defineProperty(globalThis, 'window', { configurable: true, value: browser })
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: { getItem: key => storage.get(key) ?? null, setItem: (k, v) => storage.set(k, v), removeItem: k => storage.delete(k) }
  })
  t.after(() => {
    http.defaults.adapter = adapter
    for (const [key, descriptor] of globals) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor)
      else delete globalThis[key]
    }
  })
  browser.pinia = createPinia()
  setActivePinia(browser.pinia)
  return browser
}

test('administration paths match case-insensitively at a path boundary', () => {
  assert.equal(resolveAuthAudience('/flex/ADMIN/dashboard'), 'admin')
  assert.equal(resolveAuthAudience('/Flex/administrator'), 'user')
})

const tick = () => new Promise(setImmediate)

test('an old queue cannot write into a new account or block its first progress update', async t => {
  browserSession(t).location.pathname = '/Flex/watch/a'
  const auth = useAuthStore()
  const store = useWatchStore()
  const writes = []
  let release
  http.defaults.adapter = async config => {
    writes.push([config.headers.Authorization, JSON.parse(config.data)])
    if (writes.length === 1) await new Promise(resolve => { release = resolve })
    return { config, status: 200, headers: {}, data: {} }
  }
  const sample = { mediaId: 'a', progressSeconds: 15, durationSeconds: 120 }
  auth.setSession('token-a', { id: 'A' })
  const previous = auth.viewerSession
  const first = store.saveHistory(sample, previous)
  const queued = store.saveHistory({ ...sample, progressSeconds: 20 }, previous)
  await tick()
  assert.equal(writes.length, 1)
  auth.logout()
  auth.setSession('token-b', { id: 'B' })
  const next = { ...sample, progressSeconds: 4 }
  const fresh = store.saveHistory(next, auth.viewerSession)
  await tick()
  assert.deepEqual(writes, [['Bearer token-a', sample], ['Bearer token-b', next]])
  // Reusing a credential after logout must not revive an old generation.
  auth.logout()
  auth.setSession('token-a', { id: 'A' })
  release()
  await Promise.all([first, queued, fresh])
  assert.equal(writes.length, 2)
  assert.equal(store.savingHistory, false)
})

test('a storage change before the browser event invalidates sampled and dispatching requests', async t => {
  browserSession(t).location.pathname = '/Flex/watch/a'
  const auth = useAuthStore()
  auth.setSession('token-a', { id: 'A' })
  const session = auth.viewerSession
  let sent = 0
  http.defaults.adapter = async config => {
    sent++
    return { config, status: 200, headers: {}, data: {} }
  }
  const sample = { mediaId: 'a', progressSeconds: 20, durationSeconds: 100 }
  const queued = useWatchStore().saveHistory(sample, session)
  localStorage.setItem(USER_TOKEN_STORAGE_KEY, 'token-b')
  await queued
  assert.equal(auth.user.id, 'A')
  assert.equal(session.isCurrent(), false)
  await assert.rejects(http.post('/users/me/history', sample, { isSessionCurrent: session.isCurrent }),
    { code: 'ERR_CANCELED' })
  assert.equal(sent, 0)
})

test('one viewer’s saves finish before remove and clear, and an old list cannot delete new history', async t => {
  const browser = browserSession(t)
  browser.location.pathname = '/Flex/history'
  browser.setTimeout = () => {}
  const auth = useAuthStore()
  const store = useWatchStore()
  const profile = useProfileStore()
  auth.setSession('token-a', { id: 'A' })
  const requests = []
  let release
  http.defaults.adapter = async config => {
    requests.push([config.method, config.url, config.headers.Authorization])
    if (config.method === 'post') await new Promise(resolve => { release = resolve })
    return { config, status: 200, headers: {}, data: [{ mediaId: 'a' }, { mediaId: 'b' }] }
  }
  await profile.fetchHistory()
  const save = store.saveHistory({ mediaId: 'a', progressSeconds: 27, durationSeconds: 100 }, auth.viewerSession)
  const remove = profile.removeHistory('a')
  const clear = profile.clearHistory()
  await tick()
  assert.deepEqual(requests.map(([method]) => method), ['get', 'post'])
  release()
  await Promise.all([save, remove, clear])
  assert.deepEqual(requests.slice(2), [
    ['delete', '/users/me/history/a', 'Bearer token-a'],
    ['delete', '/users/me/history', 'Bearer token-a']
  ])
  assert.equal(profile.history.length, 0)
  await profile.fetchHistory()
  const pendingSave = store.saveHistory({ mediaId: 'a', progressSeconds: 6, durationSeconds: 100 }, auth.viewerSession)
  const pendingRemove = profile.removeHistory('a')
  const pendingClear = profile.clearHistory()
  await tick()
  localStorage.setItem(USER_TOKEN_STORAGE_KEY, 'token-b')
  release()
  await Promise.all([pendingSave, pendingRemove, pendingClear])
  auth.setSession('token-b', { id: 'B' })
  await profile.removeHistory('a')
  await profile.clearHistory()
  assert.equal(requests.filter(([method]) => method === 'delete').length, 2)
  assert.equal(profile.history.length, 2)
})

test('a tab switching viewers discards the old player sample and reloads the correct resume position', async t => {
  const browser = browserSession(t)
  browser.location.pathname = '/Flex/watch/a'
  const authStore = useAuthStore()
  const watchStore = useWatchStore()
  authStore.setSession('token-a', { id: 'A' })
  authStore.initialized = true
  const route = reactive({ params: { id: 'a' }, query: {}, meta: {} })
  const router = { currentRoute: ref(route) }
  const writes = []
  http.defaults.adapter = async config => {
    let data
    if (config.url === '/auth/me') data = { id: 'B' }
    else if (config.url === '/users/me/history') {
      writes.push([config.headers.Authorization, JSON.parse(config.data)])
    } else if (config.url.endsWith('/comments')) data = []
    else if (config.url.endsWith('/outline')) data = { ready: false }
    else data = { media: { id: config.url.split('/').at(-1) }, resumeSeconds: config.headers.Authorization === 'Bearer token-b' ? 42 : 0 }
    return { config, status: 200, headers: {}, data }
  }
  const main = fs.readFileSync(new URL('../src/main.js', import.meta.url), 'utf8')
  const listener = main.slice(main.indexOf("window.addEventListener('storage'"), main.indexOf("window.addEventListener('streamflex:unauthorized'"))
  vm.runInNewContext(listener, {
    window: browser, authStore, readToken, USER_TOKEN_STORAGE_KEY, router, useProfileStore, pinia: browser.pinia
  })
  const source = fs.readFileSync(new URL('../src/views/WatchView.vue', import.meta.url), 'utf8')
  const setup = source.slice(source.indexOf('const route = useRoute()'), source.indexOf('</script>'))
  const scope = effectScope()
  t.after(() => scope.stop())
  let unmount
  const page = scope.run(() => vm.runInNewContext(setup + '\n({ handleProgress, flushHistory, startSeconds })', {
    computed, ref, watch, useRoute: () => route, useRouter: () => router,
    useAuthStore: () => authStore, useWatchStore: () => watchStore,
    useProfileStore: () => ({}), useToastStore: () => ({}), useScrollReveal() {},
    useRealtimeRefresh() {}, debounceRefresh: fn => fn, onBeforeUnmount: fn => { unmount = fn }
  }))
  const progress = (seconds, owner = authStore.user?.id) => page.handleProgress({ target: { currentTime: seconds, duration: 120 } }, owner)
  await tick()
  progress(3)
  useProfileStore().history = [{ mediaId: 'a' }]
  localStorage.setItem(USER_TOKEN_STORAGE_KEY, 'token-b')
  browser.dispatchEvent(Object.assign(new Event('storage'), { key: USER_TOKEN_STORAGE_KEY }))
  assert.equal(authStore.user, null)
  assert.equal(useProfileStore().history.length, 0)
  await page.flushHistory()
  await tick()
  assert.equal(authStore.user.id, 'B')
  assert.equal(page.startSeconds.value, 42)
  progress(30, 'A')
  await tick()
  assert.deepEqual(writes, [])
  progress(3)
  route.params.id = 'b'
  await tick()
  assert.deepEqual(writes, [['Bearer token-b', { mediaId: 'a', progressSeconds: 3, durationSeconds: 120 }]])
  progress(2)
  unmount()
  await tick()
  assert.deepEqual(writes[1], ['Bearer token-b', { mediaId: 'b', progressSeconds: 2, durationSeconds: 120 }])
  localStorage.removeItem(USER_TOKEN_STORAGE_KEY)
  browser.dispatchEvent(Object.assign(new Event('storage'), { key: null }))
  assert.equal(authStore.viewerSession, null)
  progress(10)
  await tick()
  assert.equal(writes.length, 2)
})

test('admin job requests retain their session when the page changes and ignore an old credential error', async t => {
  const browser = browserSession(t)
  writeToken('admin', 'admin-session')
  writeToken('user', 'viewer-session')
  let fail
  http.defaults.adapter = config => new Promise((_resolve, reject) => {
    assert.equal(config.headers.Authorization, 'Bearer admin-session')
    fail = () => reject(Object.assign(new Error('expired'), { config, response: { status: 401 } }))
  })
  const first = http.get('/admin/uploads/video/jobs/example')
  browser.location.pathname = '/Flex'
  fail()
  await assert.rejects(first)
  assert.equal(readToken('user'), 'viewer-session')
  assert.equal(readToken('admin'), '')
  writeToken('admin', 'admin-session')
  const second = http.get('/admin/uploads/video/jobs/example')
  writeToken('admin', 'new-admin-session')
  fail()
  await assert.rejects(second)
  assert.equal(readToken('admin'), 'new-admin-session')
})

test('admin sign-in validates the returned role before changing either saved session', async t => {
  browserSession(t)
  writeToken('user', 'original-viewer')
  writeToken('admin', 'original-admin')
  http.defaults.adapter = async config => ({
    config, status: 200, headers: {}, data: { token: 'other-viewer', user: { id: 'other', admin: false } }
  })
  const auth = useAuthStore()
  assert.equal(await auth.login({}, { requireAdmin: true }), null)
  assert.equal(readToken('user'), 'original-viewer')
  assert.equal(readToken('admin'), 'original-admin')
  assert.ok(auth.error)
})

test('viewer sign-in rejects admin accounts without mutating either saved session', async t => {
  const browser = browserSession(t)
  browser.location.pathname = '/Flex/login'
  setActivePinia(createPinia())
  writeToken('user', 'original-viewer')
  writeToken('admin', 'original-admin')
  http.defaults.adapter = async config => ({
    config, status: 200, headers: {}, data: { token: 'new-admin', user: { id: 'u-admin', admin: true } }
  })
  const auth = useAuthStore()
  assert.equal(await auth.login({}), null)
  assert.equal(readToken('user'), 'original-viewer')
  assert.equal(readToken('admin'), 'original-admin')
  assert.ok(auth.error)
})

test('login redirects preserve audience, route boundaries and ordinary deep links', () => {
  assert.equal(loginRedirect('/Flex/Admin/dashboard'), '/Flex')
  assert.equal(loginRedirect('/Flex/A'), '/Flex/A')
  assert.equal(loginRedirect('/Flex-archive'), '/Flex')
  assert.equal(loginRedirect('/Flex/LOGIN?next=1'), '/Flex')
  assert.equal(loginRedirect('/flex/admin/Login?next=1', 'admin'), '/Flex/admin')
  assert.equal(loginRedirect('/Flex/admin/media/a?sort=latest', 'admin'), '/Flex/admin/media/a?sort=latest')
})

test('requests and sign-in work in tab memory when storage is inaccessible', async t => {
  browserSession(t)
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, get() { throw new Error('denied') } })
  writeToken('user', 'ephemeral')
  const viewers = []
  http.defaults.adapter = async config => {
    assert.equal(config.headers.Authorization, 'Bearer ephemeral')
    viewers.push(config.headers['X-StreamFlex-Viewer'])
    return { config, status: 200, headers: {}, data: {} }
  }
  await http.get('/media', { authAudience: 'user' })
  await http.get('/media', { authAudience: 'user' })
  assert.ok(viewers[0])
  assert.equal(viewers[0], viewers[1])
  clearToken('user')
  assert.equal(readToken('user'), '')
})

test('session changes replace the realtime socket and ignore late events from its predecessor', async t => {
  const browser = browserSession(t)
  browser.location = { protocol: 'https:', host: 'example.test', pathname: '/Flex' }
  const sockets = []
  class Socket extends EventTarget {
    static CONNECTING = 0
    static OPEN = 1
    readyState = 0
    sent = []
    constructor(url) { super(); this.url = url; sockets.push(this) }
    open() { this.readyState = Socket.OPEN; this.dispatchEvent(new Event('open')) }
    send(data) { this.sent.push(data) }
    close() { this.readyState = 3 }
  }
  const socketDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'WebSocket')
  Object.defineProperty(globalThis, 'WebSocket', { configurable: true, value: Socket })
  t.after(() => {
    if (socketDescriptor) Object.defineProperty(globalThis, 'WebSocket', socketDescriptor)
    else delete globalThis.WebSocket
  })
  browser.WebSocket = Socket
  const heartbeats = new Map()
  const reconnects = new Map()
  let nextTimer = 0
  const schedule = timers => callback => { timers.set(++nextTimer, callback); return nextTimer }
  t.mock.method(globalThis, 'setInterval', schedule(heartbeats))
  t.mock.method(globalThis, 'clearInterval', id => heartbeats.delete(id))
  t.mock.method(globalThis, 'setTimeout', schedule(reconnects))
  t.mock.method(globalThis, 'clearTimeout', id => reconnects.delete(id))

  const authStore = useAuthStore()
  const realtimeStore = useRealtimeStore()
  const main = fs.readFileSync(new URL('../src/main.js', import.meta.url), 'utf8')
  const bindWatcher = main.slice(main.indexOf('watch(() =>'), main.indexOf('realtimeStore.subscribe'))
  const stop = vm.runInNewContext(bindWatcher, { watch, authStore, realtimeStore })
  try {
    const guest = sockets.at(-1)
    guest.open()
    assert.deepEqual(guest.sent, [])
    authStore.setSession('viewer-session', { id: 'viewer', admin: false })
    const viewer = sockets.at(-1)
    assert.notEqual(viewer, guest)
    viewer.open()
    assert.deepEqual(viewer.sent, ['Bearer viewer-session'])
    assert.equal(heartbeats.size, 1)

    guest.dispatchEvent(new MessageEvent('message', { data: JSON.stringify({ type: 'stale' }) }))
    guest.dispatchEvent(new Event('error'))
    guest.dispatchEvent(new Event('close'))
    assert.equal(realtimeStore.lastEvent, null)
    assert.equal(realtimeStore.lastError, '')
    assert.equal(realtimeStore.connected, true)
    assert.equal(reconnects.size, 0)
    assert.equal(heartbeats.size, 1)
    for (const beat of heartbeats.values()) beat()
    assert.equal(viewer.sent.at(-1), 'ping')

    writeToken('admin', 'admin-session')
    browser.location.pathname = '/Flex/admin'
    http.defaults.adapter = async config => ({ config, status: 200, headers: {}, data: { id: 'admin', admin: true } })
    await authStore.initialize('admin')
    const admin = sockets.at(-1)
    admin.open()
    assert.notEqual(admin, viewer)
    assert.deepEqual(admin.sent, ['Bearer admin-session'])
    authStore.logout()
    const anonymous = sockets.at(-1)
    anonymous.open()
    assert.notEqual(anonymous, admin)
    assert.deepEqual(anonymous.sent, [])
    assert.equal(heartbeats.size, 1)
  } finally {
    stop()
    realtimeStore.disconnect()
  }
})
