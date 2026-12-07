import { animate, stagger } from 'animejs'
import { onBeforeUnmount, onMounted, watch } from 'vue'

export function useScrollReveal(rootRef, watchSource = null) {
  let observer = null
  let rafHandle = 0
  const activeAnims = []
  const revealed = new WeakSet()

  function scan() {
    const root = rootRef.value
    if (!root) return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const targets = Array.from(root.querySelectorAll('[data-scroll-reveal]'))
    if (reduced) {
      targets.forEach((el) => {
        el.style.opacity = ''
        el.style.transform = ''
      })
      return
    }

    if (!observer) {
      observer = new IntersectionObserver((entries) => {
        const batch = []
        for (const entry of entries) {
          if (entry.isIntersecting && !revealed.has(entry.target)) {
            revealed.add(entry.target)
            observer.unobserve(entry.target)
            batch.push(entry.target)
          }
        }
        if (batch.length) {
          activeAnims.push(animate(batch, {
            opacity: [0, 1],
            y: [26, 0],
            filter: ['blur(4.5px)', 'blur(0px)'],
            duration: 720,
            delay: stagger(72),
            ease: 'outExpo',
            onComplete: () => {
              batch.forEach((el) => {
                el.style.opacity = ''
                el.style.transform = ''
                el.style.filter = ''
                el.style.willChange = ''
              })
            }
          }))
        }
      }, { threshold: 0.08, rootMargin: '0px 0px -36px 0px' })
    }

    for (const el of targets) {
      if (!revealed.has(el)) {
        el.style.opacity = '0'
        el.style.transform = 'translate3d(0, 26px, 0)'
        el.style.filter = 'blur(4.5px)'
        el.style.willChange = 'transform, opacity, filter'
        observer.observe(el)
      }
    }
  }

  onMounted(() => {
    cancelAnimationFrame(rafHandle)
    rafHandle = requestAnimationFrame(scan)
  })

  if (watchSource) {
    watch(watchSource, () => {
      cancelAnimationFrame(rafHandle)
      rafHandle = requestAnimationFrame(scan)
    }, { flush: 'post' })
  }

  onBeforeUnmount(() => {
    cancelAnimationFrame(rafHandle)
    activeAnims.forEach((anim) => anim?.cancel?.())
    activeAnims.length = 0
    observer?.disconnect()
    observer = null
  })
}
