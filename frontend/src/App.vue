<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { usePlanner } from './stores/planner'
import { useLive } from './stores/live'
import AppHeader from './components/AppHeader.vue'
import BuildView from './views/BuildView.vue'
import SeatsView from './views/SeatsView.vue'
import ExploreView from './views/ExploreView.vue'
import SavedView from './views/SavedView.vue'
import CourseDrawer from './components/CourseDrawer.vue'
import ToastStack from './components/ToastStack.vue'

const planner = usePlanner(), live = useLive()
const views = { build: BuildView, seats: SeatsView, explore: ExploreView, saved: SavedView }
const read = () => views[location.hash.slice(1)] ? location.hash.slice(1) : 'build'
const tab = ref(read())
const navigate = name => { tab.value = name; history.replaceState(null, '', `#${name}`) }
const onHash = () => { if (!location.hash.startsWith('#plan=')) tab.value = read() }
const current = computed(() => views[tab.value])

function onKey(e) {
  if (e.metaKey || e.ctrlKey || e.altKey || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) { return }
  if (e.key === 'Escape') planner.focusCode = null
  if (tab.value !== 'build' || planner.focusCode) return
  if (e.key === 'ArrowLeft') planner.step(-1)
  else if (e.key === 'ArrowRight') planner.step(1)
  else if (e.key === 's') planner.savePlan()
  else if (e.key === '/') { e.preventDefault(); document.getElementById('course-search')?.focus() }
}
onMounted(async () => {
  window.addEventListener('keydown', onKey); window.addEventListener('hashchange', onHash)
  await planner.start(); live.start()
})
onUnmounted(() => { window.removeEventListener('keydown', onKey); window.removeEventListener('hashchange', onHash) })
watch(tab, () => { planner.focusCode = null })
</script>

<template>
  <div class="app">
    <AppHeader :tab="tab" @navigate="navigate" class="no-print" />
    <div v-if="planner.error" class="banner no-print" role="alert"><span>{{ planner.error }}</span><button class="btn sm" @click="planner.terms.length ? planner.loadCourses() : planner.start()">Try again</button></div>
    <main><component :is="current" @navigate="navigate" /></main>
    <CourseDrawer />
    <ToastStack />
  </div>
</template>

<style>
.app { height: 100%; display: flex; flex-direction: column; } main { flex: 1; min-height: 0; }
.banner { display: flex; align-items: center; justify-content: center; gap: 12px; padding: 7px 16px; background: var(--bad-soft); font-size: 13px; }
@media print { .app, main { display: block; height: auto; } }
</style>
