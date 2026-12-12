<template>
  <header class="member-hero">
    <div class="member-hero__inner">
      <div class="member-copy">
        <span class="member-label">StreamFlex Pro</span>
        <h1>{{ response.heroTitle }}</h1>
        <p>{{ response.heroDescription }}</p>
        <ul class="member-benefits">
          <li v-for="item in response.benefits" :key="item">{{ item }}</li>
        </ul>
        <div class="member-actions">
          <button class="primary-button" type="button" :disabled="loading || checkoutBlocked" @click="$emit('action')">
            {{ checkoutBlocked ? '支付渠道暂不可用' : loading ? '处理中...' : response.ctaLabel }}
          </button>
          <RouterLink v-if="response.vipActive" to="/Flex/profile" class="ghost-button ghost-button--light">管理会员</RouterLink>
        </div>
      </div>
      <div
        ref="ticketRef"
        class="member-ticket"
        @pointermove="tiltTicket"
        @pointerleave="resetTicket"
      >
        <ExperimentCanvas class="ticket-plate" id="exp-02" :params="ticketParams" />
        <div class="ticket-glare" aria-hidden="true"></div>
        <div class="ticket-type"><b>SF</b><span>/ PRO PASS</span></div>
        <div class="ticket-footer"><span>会员通行证</span><span v-if="response.vipActive">{{ response.vipExpireAt || '已生效' }}</span><i aria-hidden="true"></i></div>
      </div>
    </div>
  </header>
</template>

<script setup>
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import ExperimentCanvas from '@/components/lab/ExperimentCanvas.vue'
import { experimentDefaults } from '@/components/lab/experimentRenderers'

const ticketParams = experimentDefaults('exp-02')
const ticketRef = ref(null)
const props = defineProps({ response: { type: Object, required: true }, loading: Boolean })
const checkoutBlocked = computed(() => !props.response.vipActive && props.response.checkoutAvailable !== true)
defineEmits(['action'])

function tiltTicket(event) {
  if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches || !ticketRef.value) return
  const rect = ticketRef.value.getBoundingClientRect()
  const px = (event.clientX - rect.left) / Math.max(1, rect.width)
  const py = (event.clientY - rect.top) / Math.max(1, rect.height)
  ticketRef.value.style.setProperty('--tx', `${((0.5 - py) * 12).toFixed(2)}deg`)
  ticketRef.value.style.setProperty('--ty', `${((px - 0.5) * 14).toFixed(2)}deg`)
  ticketRef.value.style.setProperty('--gx', `${(px * 100).toFixed(1)}%`)
  ticketRef.value.style.setProperty('--gy', `${(py * 100).toFixed(1)}%`)
  ticketRef.value.style.setProperty('--g-alpha', '1')
}

function resetTicket() {
  if (!ticketRef.value) return
  ticketRef.value.style.setProperty('--tx', '0deg')
  ticketRef.value.style.setProperty('--ty', '0deg')
  ticketRef.value.style.setProperty('--g-alpha', '0')
}
</script>

<style scoped>
.member-hero {
  position: relative;
  overflow: hidden;
  padding: clamp(108px, 11vw, 170px) var(--folio-gutter) clamp(56px, 7vw, 104px);
  color: #f3f1ec;
  background: #16171a;
}
.member-hero__inner {
  max-width: 1380px;
  margin: 0 auto;
  display: grid;
  grid-template-columns: minmax(0, 1.2fr) minmax(245px, 0.8fr);
  align-items: center;
  gap: clamp(28px, 5vw, 72px);
}
.member-copy { position: relative; z-index: 1; }
.member-label { display: inline-flex; align-items: center; gap: 9px; font: 600 12px var(--font-mono,ui-monospace,monospace); letter-spacing: .1em; text-transform: uppercase; color: #ddf7e5; }
.member-label::before { content: ''; height: 6px; width: 6px; border-radius: 50%; background: #22c55e; box-shadow: 0 0 8px rgba(34, 197, 94, 0.8); }
.member-copy h1 { margin: 16px 0 14px; font-family: var(--font-display); font-size: clamp(36px,4.6vw,68px); font-weight: 700; line-height: 1.06; letter-spacing: -.045em; text-wrap: balance; }
.member-copy p { margin: 0; max-width: 54ch; color: #d3d1ca; font-size: 15.5px; line-height: 1.72; }
.member-benefits { display: flex; flex-wrap: wrap; gap: 10px 22px; padding: 0; margin: 20px 0 0; list-style: none; font: 550 12px/1.5 var(--font-mono); color: #d3d1ca; }
.member-benefits li::before { content: '＋'; margin-right: 6px; color: #22c55e; }
.member-actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 28px; }
.member-actions .primary-button { background: #f3f1ec; border-color: #f3f1ec; color: #121315; }
.member-actions .primary-button:hover:not(:disabled) { background: #ffffff; border-color: #ffffff; }
.member-ticket {
  position: relative; isolation: isolate; overflow: hidden; display: flex; flex-direction: column; justify-content: space-between;
  width: 100%; max-width: 405px; aspect-ratio: 1.76; padding: clamp(16px,2vw,30px);
  transform: perspective(900px) rotate(-5deg) rotateX(var(--tx, 0deg)) rotateY(var(--ty, 0deg));
  justify-self: center; border-radius: 10px; border: 1px solid rgba(255, 255, 255, 0.24); background: #eae7df; color: #141518;
  box-shadow: 0 22px 60px rgba(6, 6, 7, 0.58);
  transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1);
}
.ticket-glare {
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: var(--g-alpha, 0);
  background: radial-gradient(220px circle at var(--gx, 50%) var(--gy, 50%), rgba(255, 255, 255, 0.45), transparent 65%);
  transition: opacity 0.25s ease;
}
.ticket-plate { position: absolute; inset: 0; width: 100%; height: 100%; z-index: -1; opacity: .6; filter: grayscale(1) invert(1); mix-blend-mode: multiply; }
.ticket-type, .ticket-footer { pointer-events: none; }
.ticket-type { display: flex; align-items: baseline; gap: 8px; font-family: var(--font-display, sans-serif); }
.ticket-type b { font-size: clamp(40px,6vw,88px); letter-spacing: -.08em; line-height: .95; }
.ticket-type span, .ticket-footer { font: 600 10px var(--font-mono,ui-monospace,monospace); letter-spacing: .07em; }
.ticket-footer { display: flex; align-items: center; gap: 10px; padding-top: 10px; border-top: 1px solid #55564d; }
.ticket-footer i { width: 40px; height: 13px; margin-left: auto; background: repeating-linear-gradient(90deg,#181917 0 2px,transparent 2px 4px,#181917 4px 5px,transparent 5px 8px); }
@media (max-width: 760px) { .member-hero__inner { grid-template-columns: 1fr; } .member-ticket { max-width: 260px; justify-self: start; transform: rotate(-2deg); margin: 6px 0 0; } }
</style>
