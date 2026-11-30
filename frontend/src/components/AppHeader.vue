<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { usePlanner } from '../stores/planner'
import { useLive } from '../stores/live'
import { ago } from '../utils/format'
import Icon from './Icon.vue'
defineProps({ tab: String })
defineEmits(['navigate'])
const planner = usePlanner(), live = useLive()
const tabs = [['build', 'Plan'], ['seats', 'Seats'], ['explore', 'Explore'], ['saved', 'Saved']]
const tick = ref(0)
let timer
onMounted(() => { timer = setInterval(() => tick.value++, 5000) })
onUnmounted(() => clearInterval(timer))
const updated = computed(() => { tick.value; return planner.refreshedAt ? ago(planner.refreshedAt) : null })
const savedCount = computed(() => planner.saved.filter(p => p.term === planner.term).length)

let stored = null
try { stored = localStorage.getItem('ucr-theme') } catch { /* ignore */ }
const dark = ref(stored ? stored === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches)
if (stored) document.documentElement.dataset.theme = stored
function toggleTheme() {
  dark.value = !dark.value
  document.documentElement.dataset.theme = dark.value ? 'dark' : 'light'
  try { localStorage.setItem('ucr-theme', dark.value ? 'dark' : 'light') } catch { /* ignore */ }
}
</script>

<template>
  <header>
    <div class="brand"><svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><rect x="1" y="1" width="20" height="20" rx="5" fill="var(--blue)" /><rect x="5" y="5" width="3.400" height="8" rx="1" fill="var(--gold)" /><rect x="9.300" y="8" width="3.400" height="9" rx="1" fill="#fff" /><rect x="13.600" y="5" width="3.400" height="5" rx="1" fill="var(--gold)" /></svg><strong>UCR Scheduler</strong></div>
    <label class="sr" for="term">Term</label>
    <select id="term" class="field sm term" :value="planner.term" @change="planner.setTerm($event.target.value)" :disabled="!planner.terms.length">
      <option v-for="t in planner.terms" :key="t.code" :value="t.code">{{ t.label.replace(' (View Only)', '') }}{{ t.view_only ? ' (past)' : '' }}</option>
    </select>
    <nav aria-label="Views"><button v-for="[id, label] in tabs" :key="id" :aria-current="tab === id ? 'page' : undefined" @click="$emit('navigate', id)">{{ label }}<span v-if="id === 'saved' && savedCount" class="count">{{ savedCount }}</span><span v-if="id === 'seats' && live.unread" class="count hot" :aria-label="`${live.unread} new alerts`">{{ live.unread }}</span></button></nav>
    <div class="right">
      <button v-if="planner.codes.length" class="live" :class="{ off: !live.auto, err: planner.liveError }" :aria-pressed="live.auto" @click="live.auto = !live.auto" :title="planner.liveError || (live.auto ? 'Seat counts refresh every 45 seconds. Click to pause.' : 'Live updates paused. Click to resume.')"><i />{{ planner.liveError ? 'Seats unverified' : live.auto ? 'Live' : 'Paused' }}<span v-if="updated" class="when">{{ updated }}</span></button>
      <button class="btn ghost icon" :aria-label="dark ? 'Use light theme' : 'Use dark theme'" @click="toggleTheme"><Icon :name="dark ? 'sun' : 'moon'" /></button>
    </div>
  </header>
</template>

<style scoped>
header { display: flex; align-items: center; gap: 14px; min-height: 52px; padding: 0 16px; background: var(--surface); border-bottom: 1px solid var(--line); flex: none; }
.brand { display: flex; align-items: center; gap: 8px; letter-spacing: -.02em; font-size: 15px; white-space: nowrap; } .term { width: auto; }
nav { display: flex; align-self: stretch; gap: 2px; } nav button { position: relative; border: 0; background: none; padding: 0 12px; color: var(--ink-2); font-weight: 540; cursor: pointer; display: flex; align-items: center; gap: 6px; } nav button:hover { color: var(--ink); } nav [aria-current] { color: var(--ink); } nav [aria-current]::after { content: ''; position: absolute; inset: auto 10px -1px; height: 2px; background: var(--gold); }
.count { min-width: 18px; padding: 0 5px; border-radius: 9px; background: var(--line-2); font-size: 11.5px; line-height: 18px; text-align: center; } .count.hot { background: var(--bad); color: var(--surface); }
.right { margin-left: auto; display: flex; align-items: center; gap: 6px; } .live { display: flex; align-items: center; gap: 7px; border: 0; background: none; padding: 5px 8px; border-radius: 7px; cursor: pointer; font-size: 13px; font-weight: 540; } .live:hover { background: var(--line-2); } .live i { width: 8px; height: 8px; border-radius: 50%; background: var(--good); box-shadow: 0 0 0 3px var(--good-soft); } .live.off i { background: var(--ink-3); box-shadow: none; } .live.err i { background: var(--warn); box-shadow: 0 0 0 3px var(--warn-soft); } .when { color: var(--ink-3); font-weight: 400; }
@media (max-width: 720px) { header { flex-wrap: wrap; gap: 8px; padding: 8px 12px 0; } .brand strong { display: none; } nav { order: 5; width: 100%; height: 38px; } nav button { flex: 1; justify-content: center; } .when { display: none; } }
</style>
