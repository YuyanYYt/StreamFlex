import assert from 'node:assert/strict'
import test from 'node:test'
import { createExperiments, RENDERERS } from '../src/components/lab/experimentRenderers.js'

test('the FLEX mask is read once for each font, including after the web font loads', async t => {
  let loads = 0
  let reads = 0
  let fontReady = false
  let finishLoad
  const mask = {
    fillText() {},
    getImageData(_x, _y, width, height) {
      reads++
      return { width, height, data: new Uint8ClampedArray(width * height * 4) }
    }
  }
  const previous = globalThis.document
  globalThis.document = {
    fonts: {
      check: () => fontReady,
      load() {
        loads++
        return new Promise(resolve => { finishLoad = resolve })
      }
    },
    createElement: () => ({ getContext: () => mask })
  }
  t.after(() => { globalThis.document = previous })
  const canvas = new Proxy({}, { get: () => () => {} })
  const experiment = createExperiments()['exp-05']
  const draw = () => RENDERERS['exp-05'](canvas, 64, 48, 0, .016, experiment)
  for (let i = 0; i < 60; i++) draw()
  assert.equal(reads, 1)
  assert.equal(loads, 1)
  fontReady = true
  finishLoad()
  await Promise.resolve()
  draw()
  draw()
  assert.equal(reads, 2)
})
