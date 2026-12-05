// The reference was a multi-page site. Give each native effect the lifetime of its Vue route.
export function effectScope() {
  const controller = new AbortController()
  const frames = new Set(), timers = new Set(), observers = new Set(), disposers = []
  function listen(target, type, handler, options = {}) {
    target.addEventListener(type, handler, { ...options, signal: controller.signal })
  }
  function frame(callback) {
    if (controller.signal.aborted) return 0
    const id = requestAnimationFrame(time => { frames.delete(id); callback(time) })
    frames.add(id)
    return id
  }
  function stopFrame(id) { cancelAnimationFrame(id); frames.delete(id) }
  function delay(callback, ms) {
    if (controller.signal.aborted) return 0
    const id = setTimeout(() => { timers.delete(id); callback() }, ms)
    timers.add(id)
    return id
  }
  function stopDelay(id) { clearTimeout(id); timers.delete(id) }
  function observe(Type, callback, options) {
    const observer = new Type(callback, options)
    observers.add(observer)
    return observer
  }
  function dispose() {
    controller.abort()
    frames.forEach(cancelAnimationFrame)
    timers.forEach(clearTimeout)
    observers.forEach(observer => observer.disconnect())
    disposers.forEach(fn => fn())
  }
  return { listen, frame, stopFrame, delay, stopDelay, observe, dispose, disposers, signal: controller.signal }
}
