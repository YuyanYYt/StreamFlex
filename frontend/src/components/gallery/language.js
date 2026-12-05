import { ref, watch } from 'vue'

const preferenceKey = 'streamflex-gallery-language'
let initial = 'zh'
try { if (localStorage.getItem(preferenceKey) === 'en') initial = 'en' } catch {}
export const language = ref(initial)

export function localizeGallery(root) {
  root.querySelectorAll('[data-i18n-en][data-i18n-zh]').forEach(el => {
    el.textContent = el.getAttribute('data-i18n-' + language.value)
  })
  root.querySelectorAll('[data-lang-panel]').forEach(el => {
    el.hidden = el.dataset.langPanel !== language.value
  })
}
watch(language, value => {
  document.documentElement.dataset.lang = value
  try { localStorage.setItem(preferenceKey, value) } catch {}
  window.dispatchEvent(new CustomEvent('fo9c:langchange', { detail: { lang: value } }))
}, { immediate: true, flush: 'sync' })
