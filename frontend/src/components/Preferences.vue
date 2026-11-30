<script setup>
import { computed } from 'vue'
import { defaultPreferences, usePlanner } from '../stores/planner'
import { DAY_SHORT, PRESETS, clockLong, metricNames, plural, range } from '../utils/format'
import Icon from './Icon.vue'
const planner = usePlanner()
const p = computed(() => planner.preferences)
const set = patch => planner.setPreferences(patch)
const preset = computed(() => Object.keys(PRESETS).find(k => JSON.stringify(PRESETS[k].weights) === JSON.stringify(planner.weights)))
const starts = Array.from({ length: 13 }, (_, i) => 420 + i * 30), ends = Array.from({ length: 17 }, (_, i) => 780 + i * 30)
const num = v => v === '' ? null : Number(v)
const toggleDay = d => set({ days_off: p.value.days_off.includes(d) ? p.value.days_off.filter(x => x !== d) : [...p.value.days_off, d].sort() })
const levels = ['Ignore', 'A little', 'Normal', 'A lot']
const reset = () => set({ ...defaultPreferences(), blocks: p.value.blocks, optional_count: p.value.optional_count })
</script>

<template>
  <section class="prefs" aria-label="Preferences">
    <div class="block"><h3>Seats</h3>
      <div class="seg" role="group" aria-label="Which seats to allow"><button :aria-pressed="p.seats === 'open'" @click="set({ seats: 'open' })">Open only</button><button :aria-pressed="p.seats === 'waitlist'" @click="set({ seats: 'waitlist' })">+ Waitlists</button><button :aria-pressed="p.seats === 'any'" @click="set({ seats: 'any' })">Any</button></div>
    </div>
    <div class="block"><h3>What makes a schedule good?</h3>
      <div class="chips"><button v-for="(v, k) in PRESETS" :key="k" class="btn sm" :class="{ on: preset === k }" :aria-pressed="preset === k" @click="planner.setWeights(v.weights)">{{ v.label }}</button></div>
      <details><summary>Fine-tune</summary><div v-for="(label, k) in metricNames" :key="k" class="slider"><label :for="`w-${k}`">{{ label }}</label><input :id="`w-${k}`" type="range" min="0" max="3" step="0.5" :value="planner.weights[k]" :aria-valuetext="levels[Math.round(planner.weights[k])]" @change="planner.setWeights({ [k]: +$event.target.value })" /><span class="muted small">{{ levels[Math.round(planner.weights[k])] }}</span></div></details>
    </div>
    <div class="block"><div class="row spread"><h3>Must follow</h3><button v-if="planner.activeFilters" class="btn ghost sm" @click="reset">Reset</button></div>
      <div class="two"><label class="label">Not before<select class="field sm" :value="p.earliest ?? ''" @change="set({ earliest: num($event.target.value) })"><option value="">Any time</option><option v-for="t in starts" :key="t" :value="t">{{ clockLong(t) }}</option></select></label><label class="label">Done by<select class="field sm" :value="p.latest ?? ''" @change="set({ latest: num($event.target.value) })"><option value="">Any time</option><option v-for="t in ends" :key="t" :value="t">{{ clockLong(t) }}</option></select></label></div>
      <div><span class="label" id="days-off">Days off</span><div class="days" role="group" aria-labelledby="days-off"><button v-for="d in 5" :key="d" :aria-pressed="p.days_off.includes(d - 1)" @click="toggleDay(d - 1)">{{ DAY_SHORT[d - 1] }}</button></div></div>
      <div class="two"><label class="label">Between classes<select class="field sm" :value="p.min_break" @change="set({ min_break: +$event.target.value })"><option :value="0">Any break</option><option :value="15">15+ min</option><option :value="20">20+ min</option><option :value="30">30+ min</option></select></label><label class="label">Delivery<select class="field sm" :value="p.delivery" @change="set({ delivery: $event.target.value })"><option value="any">Any</option><option value="in_person">In person</option><option value="online">Online</option></select></label></div>
      <div class="two"><label class="label">Min units<input class="field sm" type="number" min="0" max="40" placeholder="None" :value="p.min_units ?? ''" @change="set({ min_units: num($event.target.value) })" /></label><label class="label">Max units<input class="field sm" type="number" min="0" max="40" placeholder="None" :value="p.max_units ?? ''" @change="set({ max_units: num($event.target.value) })" /></label></div>
      <label class="check"><input type="checkbox" :checked="p.lunch" @change="set({ lunch: $event.target.checked })" /><span>Leave 30 minutes for lunch, 11 to 2</span></label>
      <label class="check"><input type="checkbox" :checked="p.avoid_final_conflicts" @change="set({ avoid_final_conflicts: $event.target.checked })" /><span>No overlapping final exams</span></label>
      <label class="check"><input type="checkbox" :checked="planner.useRmp" @change="planner.useRmp = $event.target.checked; planner.loadCourses()" /><span>Use Rate My Professors scores</span></label>
    </div>
    <div class="block"><h3>Busy times</h3><p v-if="!p.blocks.length" class="muted small">Drag on the calendar to block off work, gym or commute.</p>
      <ul v-else class="blocks"><li v-for="(b, i) in p.blocks" :key="i"><span>{{ DAY_SHORT[b.day] }} {{ range(b.start, b.end) }}</span><button class="btn ghost icon sm" :aria-label="`Remove busy time ${DAY_SHORT[b.day]} ${range(b.start, b.end)}`" @click="set({ blocks: p.blocks.filter((_, j) => j !== i) })"><Icon name="x" :size="13" /></button></li></ul>
      <button v-if="p.blocks.length > 1" class="btn ghost sm" @click="set({ blocks: [] })">Clear {{ plural(p.blocks.length, 'busy time') }}</button></div>
  </section>
</template>

<style scoped>
.prefs { display: flex; flex-direction: column; } .block { display: flex; flex-direction: column; gap: 9px; padding: 14px 0; border-top: 1px solid var(--line); } .chips { display: flex; flex-wrap: wrap; gap: 5px; } .two { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; } .label { display: flex; flex-direction: column; gap: 3px; }
.days { display: grid; grid-template-columns: repeat(5, 1fr); gap: 4px; margin-top: 3px; } .days button { min-height: 28px; border: 1px solid var(--line); border-radius: 6px; background: var(--surface); font-size: 12.500px; cursor: pointer; } .days button:hover { border-color: var(--ink-3); } .days [aria-pressed='true'] { background: var(--ink); border-color: var(--ink); color: var(--bg); }
summary { cursor: pointer; font-size: 13px; color: var(--ink-2); } .slider { display: grid; grid-template-columns: 1fr 84px 52px; align-items: center; gap: 8px; font-size: 13px; margin-top: 6px; } .slider input { accent-color: var(--blue); width: 100%; } .blocks li { display: flex; justify-content: space-between; align-items: center; font-size: 13px; }
</style>
