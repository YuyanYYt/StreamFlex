import assert from 'node:assert/strict'
import test from 'node:test'
import { effectScope, nextTick, ref } from 'vue'
import { usePlaybackAccess } from '../src/composables/usePlaybackAccess.js'

test('a temporary renewal failure preserves the playing URL and a revoked grant clears it', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const scope = effectScope()
  t.after(() => scope.stop())
  let attempts = 0
  const playback = scope.run(() => usePlaybackAccess(ref('film'), async () => {
    attempts++
    if (attempts === 2) throw new Error('offline')
    if (attempts === 4) throw { response: { status: 403, data: { message: '无播放权限' } } }
    return { data: { url: '/stream/film', expiresInSeconds: 300 } }
  }))
  await nextTick()
  t.mock.timers.tick(270000)
  await nextTick()
  assert.equal(attempts, 2)
  assert.equal(playback.url.value, '/stream/film')
  assert.equal(playback.error.value, '')
  t.mock.timers.tick(5000)
  await nextTick()
  assert.equal(attempts, 3)
  assert.equal(playback.url.value, '/stream/film')
  t.mock.timers.tick(270000)
  await nextTick()
  assert.equal(playback.url.value, '')
  assert.equal(playback.error.value, '无播放权限')
})

test('the previous issuance is cancelled and cannot replace the selected playback source', async () => {
  const scope = effectScope()
  const selection = ref('first')
  const requests = []
  const playback = scope.run(() => usePlaybackAccess(selection, (key, signal) => new Promise(resolve => {
    requests.push({ key, signal, resolve })
  })))

  try {
    assert.equal(playback.loading.value, true)
    selection.value = 'second'
    await nextTick()
    assert.equal(requests[0].signal.aborted, true)
    assert.equal(requests[1].key, 'second')

    requests[1].resolve({ data: { url: '/stream/second', expiresInSeconds: 300 } })
    await nextTick()
    requests[0].resolve({ data: { url: '/stream/first', expiresInSeconds: 300 } })
    await nextTick()
    assert.equal(playback.url.value, '/stream/second')
    assert.equal(playback.loading.value, false)

    selection.value = ''
    await nextTick()
    assert.equal(playback.url.value, '')
    assert.equal(requests[1].signal.aborted, true)
  } finally {
    scope.stop()
  }
})

test('the player can retry after issuance or media loading fails', async () => {
  const scope = effectScope()
  const selection = ref('asset')
  let attempts = 0
  const playback = scope.run(() => usePlaybackAccess(selection, async () => {
    attempts += 1
    if (attempts === 1) throw new Error('connection')
    return { data: { url: '/stream/asset', expiresInSeconds: 0 } }
  }))

  try {
    await nextTick()
    assert.equal(playback.url.value, '')
    assert.ok(playback.error.value)
    playback.retry()
    await nextTick()
    assert.equal(playback.url.value, '/stream/asset')
    assert.equal(playback.error.value, '')

    playback.reportError()
    assert.equal(playback.url.value, '')
    assert.ok(playback.error.value)
    playback.retry()
    await nextTick()
    assert.equal(playback.url.value, '/stream/asset')
  } finally {
    scope.stop()
  }
})
