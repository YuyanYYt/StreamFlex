<template>
  <RouterView v-slot="{ Component, route }">
    <Transition
      appear
      :css="false"
      mode="out-in"
      @before-enter="beforeEnter"
      @enter="(element, done) => enter(element, done)"
      @leave="(element, done) => leave(element, done)"
      @after-enter="afterEnter"
      @enter-cancelled="afterEnter"
    >
      <div
        :key="routeKey(route)"
        class="route-transition-frame"
        :class="`route-transition-frame--${scope}`"
        :data-route-transition-scope="scope"
        :data-fixed-stage="route.name === 'home' || route.name === 'optical-lab' ? 'true' : undefined"
      >
        <component :is="Component" />
      </div>
    </Transition>
  </RouterView>
</template>

<script setup>
import { animate, remove, stagger } from 'animejs'
import { RouterView } from 'vue-router'

const props = defineProps({
  scope: {
    type: String,
    default: 'app'
  }
})

const STAGGER_SELECTOR = [
  '.works-hero',
  '.member-hero',
  '.notes-hero-head',
  '.note-row',
  '.content-card',
  '.media-card',
  '.history-card',
  '.account-form-panel',
  '.studio-access__card',
  '.admin-panel',
  '.admin-subpanel',
  '.studio-stat',
  '.admin-media-row',
  '.admin-comment-media-card',
  '.admin-upload-card',
  '.info-tile'
].join(',')

const TRANSITION_CONFIG = {
  app: {
    enterDuration: 560,
    leaveDuration: 260,
    enterOffsetX: 0,
    enterOffsetY: 20,
    leaveOffsetX: 0,
    leaveOffsetY: -12,
    startScale: 0.985,
    leaveScale: 0.992,
    staggerStart: 90,
    staggerStep: 38
  },
  auth: {
    enterDuration: 460,
    leaveDuration: 220,
    enterOffsetX: 0,
    enterOffsetY: 14,
    leaveOffsetX: 0,
    leaveOffsetY: -8,
    startScale: 0.99,
    leaveScale: 0.996,
    staggerStart: 70,
    staggerStep: 34
  },
  'admin-shell': {
    enterDuration: 460,
    leaveDuration: 220,
    enterOffsetX: 0,
    enterOffsetY: 12,
    leaveOffsetX: 0,
    leaveOffsetY: -8,
    startScale: 0.99,
    leaveScale: 0.996,
    staggerStart: 70,
    staggerStep: 30
  },
  'admin-page': {
    enterDuration: 420,
    leaveDuration: 180,
    enterOffsetX: 18,
    enterOffsetY: 8,
    leaveOffsetX: -10,
    leaveOffsetY: 0,
    startScale: 0.992,
    leaveScale: 0.998,
    staggerStart: 55,
    staggerStep: 26
  }
}

function routeKey(route) {
  if (props.scope === 'admin-shell') {
    return route.matched.find((record) => record.name === 'admin')?.path || route.path
  }

  if (props.scope === 'admin-page' || route.meta.inPlaceParams) {
    return String(route.name || route.path)
  }

  return route.meta.inPlaceQuery ? route.path : route.fullPath
}

function beforeEnter(element) {
  if (shouldReduceMotion()) {
    element.style.opacity = '1'
    element.style.transform = ''
    return
  }

  const config = resolveConfig()
  remove(element)
  remove(getStaggerTargets(element))
  element.style.opacity = '0'
  element.style.transform = element.dataset.fixedStage === 'true'
    ? ''
    : `translate3d(${config.enterOffsetX}px, ${config.enterOffsetY}px, 0) scale(${config.startScale})`
}

function enter(element, done) {
  if (shouldReduceMotion()) {
    done()
    return
  }

  const config = resolveConfig()
  if (element.dataset.fixedStage === 'true') {
    animate(element, {
      opacity: 1,
      duration: 320,
      ease: 'outCubic',
      onComplete: done
    })
    return
  }

  const targets = getStaggerTargets(element)

  targets.forEach((target) => {
    target.style.opacity = '0'
    target.style.transform = 'translate3d(0, 16px, 0)'
  })

  animate(element, {
    opacity: 1,
    x: 0,
    y: 0,
    scale: 1,
    duration: config.enterDuration,
    ease: 'outExpo',
    onComplete: done
  })

  if (targets.length) {
    animate(targets, {
      opacity: 1,
      y: 0,
      duration: Math.max(300, config.enterDuration - 80),
      delay: stagger(config.staggerStep, { start: config.staggerStart }),
      ease: 'outCubic'
    })
  }
}

function leave(element, done) {
  if (shouldReduceMotion()) {
    done()
    return
  }

  const config = resolveConfig()
  remove(element)
  if (element.dataset.fixedStage === 'true') {
    animate(element, {
      opacity: 0,
      duration: 200,
      ease: 'inCubic',
      onComplete: done
    })
    return
  }

  animate(element, {
    opacity: 0,
    x: config.leaveOffsetX,
    y: config.leaveOffsetY,
    scale: config.leaveScale,
    duration: config.leaveDuration,
    ease: 'inCubic',
    onComplete: done
  })
}

function afterEnter(element) {
  element.style.opacity = ''
  element.style.transform = ''
  getStaggerTargets(element).forEach((target) => {
    target.style.opacity = ''
    target.style.transform = ''
  })
}

function resolveConfig() {
  return TRANSITION_CONFIG[props.scope] || TRANSITION_CONFIG.app
}

function getStaggerTargets(element) {
  return Array.from(element.querySelectorAll(STAGGER_SELECTOR))
    .filter((target) => target.closest('[data-route-transition-scope]') === element)
    .slice(0, 14)
}

function shouldReduceMotion() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}
</script>
