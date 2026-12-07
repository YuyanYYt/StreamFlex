import assert from 'node:assert/strict'
import test from 'node:test'
import { createPinia, setActivePinia } from 'pinia'
import http from '../src/api/http.js'
import { useAuthStore } from '../src/stores/auth.js'
import { readToken, resolveAuthAudience, writeToken } from '../src/utils/auth-session.js'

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
