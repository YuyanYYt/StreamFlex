import assert from 'node:assert/strict'
import test from 'node:test'
import {
  ANALYTICS_DATA,
  ARCHITECTURE_EDGES,
  ARCHITECTURE_MODULES,
  ARCHITECTURE_SWIMLANES,
  LAB_FILMS,
  PRESET_TRACES
} from '../src/components/lab/architecture/thesisArchitectureData.js'

test('thesis architecture blueprint covers all 13 modules (A1-A5, Q1-Q8) and 3 valves', () => {
  const swimlaneModules = ARCHITECTURE_SWIMLANES.flatMap((lane) => lane.modules)
  assert.deepEqual(
    swimlaneModules,
    ['A1', 'A2', 'A3', 'A4', 'A5', 'Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'Q6', 'Q7', 'Q8']
  )

  const valves = Object.values(ARCHITECTURE_MODULES).filter((m) => m.isValve).map((m) => m.id)
  assert.deepEqual(valves, ['A4', 'Q3', 'Q5'])

  for (const edge of ARCHITECTURE_EDGES) {
    assert.ok(ARCHITECTURE_MODULES[edge.from], `Missing source module ${edge.from}`)
    assert.ok(ARCHITECTURE_MODULES[edge.to], `Missing target module ${edge.to}`)
  }
})

test('preset traces reference valid indexed films, valid Q-modules, and well-formed clip citations', () => {
  const filmIds = new Set(LAB_FILMS.map((f) => f.id))
  assert.equal(PRESET_TRACES.length >= 5, true)

  for (const trace of PRESET_TRACES) {
    assert.ok(filmIds.has(trace.filmId), `Unknown filmId ${trace.filmId}`)
    assert.ok(trace.steps.length >= 5)
    for (const step of trace.steps) {
      assert.ok(ARCHITECTURE_MODULES[step.moduleId], `Unknown step module ${step.moduleId}`)
    }
    const citationIds = new Set(trace.citations.map((c) => c.id))
    const inlineRefs = [...trace.answer.matchAll(/#clip-(C\d+)/g)].map((m) => m[1])
    assert.ok(inlineRefs.length > 0, `Trace ${trace.id} should contain inline #clip-C* links`)
    for (const refId of inlineRefs) {
      assert.ok(citationIds.has(refId), `Trace ${trace.id} missing citation card for ${refId}`)
    }
  }
})

test('stage effectiveness analytics preserves optimal 0.44 cosine calibration invariant', () => {
  const samples = ANALYTICS_DATA.thresholdSamples
  const leakedAt044 = samples.filter((s) => !s.isTrueTarget && s.cosine >= 0.44 && s.idf >= 1.45)
  assert.equal(leakedAt044.length, 0)

  const leakedAt030 = samples.filter((s) => !s.isTrueTarget && s.cosine >= 0.30 && s.idf >= 1.45)
  assert.ok(leakedAt030.length >= 3)

  assert.equal(ANALYTICS_DATA.corpusProfiles.length, 3)
  const serialized = JSON.stringify({ LAB_FILMS, PRESET_TRACES, ANALYTICS_DATA, ARCHITECTURE_MODULES })
  assert.equal(serialized.includes('旧版'), false)
  assert.equal(serialized.includes('18.5×'), false)
})
