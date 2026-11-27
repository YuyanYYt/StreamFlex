import assert from 'node:assert/strict'
import test from 'node:test'
import { effectScope, nextTick, ref } from 'vue'
import { usePlaybackAccess } from '../src/composables/usePlaybackAccess.js'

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
