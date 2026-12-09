import assert from 'node:assert/strict'
import test from 'node:test'
import fs from 'node:fs'
import vm from 'node:vm'
import { watch } from 'vue'
import { useRealtimeStore } from '../src/stores/realtime.js'
import { createPinia, setActivePinia } from 'pinia'
import http from '../src/api/http.js'
import { useAuthStore } from '../src/stores/auth.js'
import { clearToken, loginRedirect, readToken, resolveAuthAudience, writeToken } from '../src/utils/auth-session.js'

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
  setActivePinia(createPinia())
  return browser
}

test('administration paths match case-insensitively at a path boundary', () => {
  assert.equal(resolveAuthAudience('/flex/ADMIN/dashboard'), 'admin')
  assert.equal(resolveAuthAudience('/Flex/administrator'), 'user')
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
