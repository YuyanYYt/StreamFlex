<template>
  <header class="member-hero">
    <div class="member-copy">
      <span class="member-label">StreamFlex Pro</span>
      <h1>{{ response.heroTitle }}</h1>
      <p>{{ response.heroDescription }}</p>
      <ul class="member-benefits">
        <li v-for="item in response.benefits" :key="item">{{ item }}</li>
      </ul>
      <div class="member-actions">
        <button class="primary-button" type="button" :disabled="loading" @click="$emit('action')">
          {{ loading ? '处理中...' : response.ctaLabel }}
        </button>
        <RouterLink v-if="response.vipActive" to="/Flex/profile" class="ghost-button ghost-button--light">管理会员</RouterLink>
      </div>
    </div>
    <div class="member-ticket">
      <ExperimentCanvas class="ticket-plate" id="exp-02" :params="ticketParams" />
      <div class="ticket-type"><b>SF</b><span>/ PRO</span></div>
      <div class="ticket-footer"><span>会员通行证</span><span v-if="response.vipActive">{{ response.vipExpireAt || '已生效' }}</span><i aria-hidden="true"></i></div>
    </div>
  </header>
</template>

<script setup>
import { RouterLink } from 'vue-router'
import ExperimentCanvas from '@/components/lab/ExperimentCanvas.vue'
import { experimentDefaults } from '@/components/lab/experimentRenderers'

const ticketParams = experimentDefaults('exp-02')
defineProps({ response: { type: Object, required: true }, loading: Boolean })
defineEmits(['action'])
</script>

<style scoped>
.member-hero { position: relative; display: grid; grid-template-columns: minmax(0,1.2fr) minmax(235px,.8fr); align-items: center; gap: clamp(24px,5vw,70px); overflow: hidden; padding: clamp(28px,5vw,76px); color: #f3f1ec; background: #16171a; }
.member-hero { padding-top: clamp(108px, 11vw, 176px); padding-bottom: clamp(56px, 7vw, 104px); }
.member-copy { position: relative; z-index: 1; }
.member-label { display: inline-flex; align-items: center; gap: 9px; font: 600 12px var(--font-mono,ui-monospace,monospace); letter-spacing: .1em; text-transform: uppercase; }
.member-label::before { content: ''; height: 6px; width: 6px; border-radius: 50%; background: #22c55e; }
.member-copy h1 { margin: 15px 0 12px; font-size: clamp(36px,4.6vw,72px); line-height: 1.13; letter-spacing: -.05em; text-wrap: balance; }
.member-copy p { margin: 0; color: #d3d1ca; font-size: 15px; line-height: 1.7; }
.member-benefits { display: flex; flex-wrap: wrap; gap: 9px 20px; padding: 0; margin: 18px 0 0; list-style: none; font-size: 12px; color: #d3d1ca; }
.member-benefits li::before { content: '＋'; margin-right: 5px; color: #8b9c8e; }
.member-actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 28px; }
.member-actions .primary-button { background: #f3f1ec; color: #121315; }
.member-ticket {
  position: relative; isolation: isolate; overflow: hidden; display: flex; flex-direction: column; justify-content: space-between;
  width: 100%; max-width: 405px; aspect-ratio: 1.76; padding: clamp(15px,2vw,30px);
  transform: rotate(-6deg); justify-self: center; border-radius: 6px; background: #eae7df; color: #141518;
  box-shadow: 0 14px 50px #06060780;
}
.ticket-plate { position: absolute; inset: 0; width: 100%; height: 100%; z-index: -1; opacity: .6; filter: grayscale(1) invert(1); mix-blend-mode: multiply; }
.ticket-type, .ticket-footer { pointer-events: none; }
.ticket-type { display: flex; align-items: baseline; gap: 8px; font-family: var(--font-display, sans-serif); }
.ticket-type b { font-size: clamp(40px,6vw,92px); letter-spacing: -.1em; line-height: .95; }
.ticket-type span, .ticket-footer { font: 600 10px var(--font-mono,ui-monospace,monospace); letter-spacing: .07em; }
.ticket-footer { display: flex; align-items: center; gap: 10px; padding-top: 10px; border-top: 1px solid #55564d; }
.ticket-footer i { width: 40px; height: 13px; margin-left: auto; background: repeating-linear-gradient(90deg,#181917 0 2px,transparent 2px 4px,#181917 4px 5px,transparent 5px 8px); }
@media (max-width: 730px) { .member-hero { grid-template-columns: 1fr; } .member-ticket { max-width: 230px; justify-self: start; margin: 5px 0; } }
</style>
