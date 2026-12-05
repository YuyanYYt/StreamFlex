import { createWaveShaderRenderer } from './waveRenderer'

// New catalog data and route transitions can add or remove a section after the shell mounts.
export function observeBoundaries(root) {
  const entries = new Map()
  const visible = new Set()
  const motion = matchMedia('(prefers-reduced-motion: reduce)')
  let frame = 0, last = -Infinity
  const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
  function paint(now) {
    frame = 0
    if (document.hidden || !visible.size) return
    if (motion.matches || now - last >= 45) {
      for (const canvas of visible) {
        const entry = entries.get(canvas)
        if (!entry) continue
        if (entry.renderer === undefined) entry.renderer = createWaveShaderRenderer(canvas)
        entry.renderer?.render({ width: canvas.clientWidth, height: canvas.clientHeight,
          time: motion.matches ? 1 : now / 1000, dpr: Math.min(devicePixelRatio, 1.5), prog: 0.5,
          isBoundary: 1, colorA: entry.from, colorB: entry.to, seed: entry.seed })
      }
      last = now
    }
    if (!motion.matches) schedule()
  }
  function schedule() { if (!frame && visible.size && !document.hidden) frame = requestAnimationFrame(paint) }
  const view = new IntersectionObserver(changes => {
    for (const change of changes) {
      if (change.isIntersecting) visible.add(change.target)
      else visible.delete(change.target)
    }
    schedule()
  }, { rootMargin: '100px' })
  function scan() {
    for (const [canvas, entry] of entries) {
      if (root.contains(canvas)) continue
      view.unobserve(canvas)
      visible.delete(canvas)
      entries.delete(canvas)
      entry.renderer?.dispose()
    }
    for (const canvas of root.querySelectorAll('.boundary-canvas')) {
      if (entries.has(canvas)) continue
      const from = canvas.dataset.from || '#16171A', to = canvas.dataset.to || '#F3F1EC'
      canvas.style.background = 'linear-gradient(' + from + ', ' + to + ')'
      entries.set(canvas, { from: rgb(from), to: rgb(to), seed: entries.size * 17.3 + 3 })
      view.observe(canvas)
    }
  }
  function hasBoundary(node) {
    return node.nodeType === 1 && (node.matches('.boundary-canvas') || node.querySelector('.boundary-canvas'))
  }
  const observer = new MutationObserver(records => {
    if (records.some(r => [...r.addedNodes, ...r.removedNodes].some(hasBoundary))) scan()
  })
  observer.observe(root, { subtree: true, childList: true })
  scan()
  document.addEventListener('visibilitychange', schedule)
  motion.addEventListener('change', schedule)
  return () => {
    observer.disconnect(); view.disconnect(); cancelAnimationFrame(frame)
    entries.forEach(entry => entry.renderer?.dispose())
    document.removeEventListener('visibilitychange', schedule)
    motion.removeEventListener('change', schedule)
  }
}
