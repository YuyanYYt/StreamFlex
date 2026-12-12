import http from './http.js'
import { readSessionValue, writeSessionValue } from '../utils/auth-session.js'

function requireCurrentSession(session) {
  if (!session?.isCurrent()) throw new Error('登录会话已变更')
}

export async function checkoutVip(session, refreshUser) {
  requireCurrentSession(session)
  const config = { authAudience: 'user', isSessionCurrent: session.isCurrent }
  const { data: plans } = await http.get('/payments/plans', config)
  requireCurrentSession(session)
  const available = plans.filter(plan => plan.checkoutAvailable === true)
  if (plans.length && !available.length) throw new Error('支付渠道暂不可用，暂时无法开通会员')

  // A previous attempt may already have reserved the last item, even if its response was lost.
  const storageKey = plan => `streamflex-checkout:${encodeURIComponent(session.userId)}:${encodeURIComponent(plan.id)}`
  const plan = available.find(item => readSessionValue(storageKey(item))) ||
    available.find(item => item.availableStock > 0)
  if (!plan) throw new Error('会员方案当前已售罄')

  const key = storageKey(plan)
  let attempt = readSessionValue(key)
  if (!attempt) {
    attempt = globalThis.crypto?.randomUUID?.() ?? `vip-${Date.now()}-${Math.random().toString(16).slice(2)}`
    writeSessionValue(key, attempt)
  }
  // Only replay creation if the original response never supplied an order ID.
  const savedOrderId = attempt.startsWith('order:') ? attempt.slice('order:'.length) : ''
  const { data: order } = savedOrderId
    ? await http.get(`/payments/orders/${encodeURIComponent(savedOrderId)}`, config)
    : await http.post('/payments/orders', { planId: plan.id }, {
        ...config,
        headers: { 'Idempotency-Key': attempt }
      })
  requireCurrentSession(session)
  if (!order.id || order.planId !== plan.id || (savedOrderId && savedOrderId !== order.id)) {
    throw new Error('订单与会员方案不匹配')
  }
  if (!savedOrderId && readSessionValue(key) === attempt) {
    attempt = `order:${order.id}`
    writeSessionValue(key, attempt)
  }
  const clearAttempt = () => {
    if (readSessionValue(key) === attempt) writeSessionValue(key, '')
  }
  if (order.status === 'CANCELLED' || order.status === 'EXPIRED') {
    clearAttempt()
    throw new Error('上次订单已关闭，请重新开通')
  }

  if (order.status !== 'PAID') {
    const checkoutPath = `/payments/orders/${encodeURIComponent(order.id)}/mock-pay`
    if (order.status !== 'PENDING' || order.provider !== 'mock' || order.checkoutUrl !== `/api${checkoutPath}`) {
      throw new Error('支付渠道暂不可用，请稍后重试')
    }
    const { data: paid } = await http.post(checkoutPath, null, config)
    requireCurrentSession(session)
    if (paid.id !== order.id || paid.status !== 'PAID') throw new Error('支付尚未完成，请稍后重试')
  }

  const user = await refreshUser()
  requireCurrentSession(session)
  clearAttempt()
  return user
}
