import assert from 'node:assert/strict'
import test from 'node:test'
import http from '../src/api/http.js'
import { checkoutVip } from '../src/api/vip-checkout.js'
import { readToken, writeToken } from '../src/utils/auth-session.js'

function signIn(userId) {
  const token = 'test-' + userId
  writeToken('user', token)
  return { userId, isCurrent: (stored = readToken('user')) => stored === token }
}

function mockApi(t, respond) {
  const previous = http.defaults.adapter
  http.defaults.adapter = async (config) => ({
    config, status: 200, data: await respond(config.url, config)
  })
  t.after(() => {
    http.defaults.adapter = previous
    writeToken('user', '')
  })
}

const plan = { id: 'year', availableStock: 1, checkoutAvailable: true }
const order = {
  id: 'ord-1', planId: plan.id, status: 'PENDING', provider: 'mock',
  checkoutUrl: '/api/payments/orders/ord-1/mock-pay'
}
const refresh = async () => ({ vipActive: true })

test('unavailable or missing checkout capability fails before any order request', async (t) => {
  const session = signIn('blocked')
  let capability = false
  mockApi(t, (url) => {
    assert.equal(url, '/payments/plans')
    return [{ ...plan, checkoutAvailable: capability }]
  })
  await assert.rejects(checkoutVip(session, refresh), /支付渠道暂不可用/)
  capability = undefined
  await assert.rejects(checkoutVip(session, refresh), /支付渠道暂不可用/)
})

test('lost order response reuses the same key even when the reservation took the last unit', async (t) => {
  const session = signIn('last-unit')
  const keys = []
  mockApi(t, (url, config) => {
    if (url === '/payments/plans') return [{ ...plan, availableStock: keys.length ? 0 : 1 }]
    if (url === '/payments/orders') {
      keys.push(config.headers.get('Idempotency-Key'))
      if (keys.length === 1) throw new Error('lost response')
      return order
    }
    assert.equal(url, '/payments/orders/ord-1/mock-pay')
    return { ...order, status: 'PAID' }
  })
  await assert.rejects(checkoutVip(session, refresh), /lost response/)
  assert.deepEqual(await checkoutVip(session, refresh), { vipActive: true })
  assert.ok(keys[0])
  assert.equal(keys[0], keys[1])
  await assert.rejects(checkoutVip(session, refresh), /已售罄/)
})

test('lost payment or profile responses recover through the existing order without paying twice', async (t) => {
  const session = signIn('paid-replay')
  let created = 0
  let queried = 0
  let paid = false
  mockApi(t, (url, config) => {
    if (url === '/payments/plans') return [plan]
    if (url === '/payments/orders') {
      created++
      return order
    }
    if (url === '/payments/orders/ord-1') {
      assert.equal(config.method, 'get')
      queried++
      return { ...order, status: 'PAID', checkoutUrl: null }
    }
    assert.equal(paid, false)
    paid = true
    throw new Error('payment acknowledgement lost')
  })
  await assert.rejects(checkoutVip(session, refresh), /acknowledgement lost/)
  await assert.rejects(checkoutVip(session, async () => { throw new Error('profile failed') }), /profile failed/)
  await checkoutVip(session, refresh)
  assert.equal(created, 1)
  assert.equal(queried, 2)
})

test('checkout keys are scoped to user and plan, and an expired order releases its key', async (t) => {
  let selected = plan
  let status = 'PENDING'
  const keys = []
  mockApi(t, (url, config) => {
    if (url === '/payments/plans') return [selected]
    if (url === '/payments/orders/ord-1') {
      assert.equal(status, 'EXPIRED')
      return { ...order, status }
    }
    assert.equal(url, '/payments/orders')
    assert.equal(JSON.parse(config.data).planId, selected.id)
    keys.push(config.headers.get('Idempotency-Key'))
    return { ...order, status, planId: selected.id, checkoutUrl: null }
  })
  const retry = id => assert.rejects(checkoutVip(signIn(id), refresh), /支付渠道暂不可用/)
  await retry('alice')
  await retry('bob')
  selected = { ...plan, id: 'month' }
  await retry('alice')
  assert.equal(new Set(keys).size, 3)
  selected = plan
  status = 'EXPIRED'
  await assert.rejects(checkoutVip(signIn('alice'), refresh), /订单已关闭/)
  assert.equal(keys.length, 3)
  status = 'PENDING'
  await retry('alice')
  assert.notEqual(keys[3], keys[0])
})

test('an account change while creating the order prevents payment and profile refresh', async (t) => {
  const session = signIn('first')
  mockApi(t, (url) => {
    if (url === '/payments/plans') return [plan]
    assert.equal(url, '/payments/orders')
    signIn('second')
    return order
  })
  await assert.rejects(checkoutVip(session, () => assert.fail('unexpected refresh')), /登录会话已变更/)
})
