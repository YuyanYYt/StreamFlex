<template>
  <div ref="root" @click="navigate" class="lab-block" id="lab-peeks" data-lab-scheme="bezel">
    <div class="lab-head">
      <h2>Series in Motion</h2>
      <div class="lab-head-right">
        <a href="/Flex/sections/series" class="lab-enter-link" data-i18n-en="Browse series" data-i18n-zh="全部剧集">Browse series</a>
      </div>
    </div>

    <div class="lab-mode-panel" data-lab-mode="bezel">
      <div class="lm-bleed-bez">
        <div class="lm-plane-bez" id="js-lm-bezel"></div>
      </div>
    </div>
  </div>
</template>
<script setup>
import { onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { mountExhibits } from './originalExhibits'
import { language, localizeGallery } from './language'
const router = useRouter()
function navigate(event) {
  const link = event.target.closest('a[href]')
  if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return
  if (link.origin !== location.origin || !link.pathname.startsWith('/Flex/')) return
  event.preventDefault()
  router.push(link.pathname + link.search + link.hash)
}
const props = defineProps({ films: { type: Array, required: true } })
const root = ref(null)
let dispose
onMounted(() => {
  localizeGallery(root.value)
  dispose = mountExhibits(root.value, props.films)
})
watch(language, () => { if (root.value) localizeGallery(root.value) })
onBeforeUnmount(() => dispose?.())
</script>
