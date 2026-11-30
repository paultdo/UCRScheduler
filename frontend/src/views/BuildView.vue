<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { usePlanner } from '../stores/planner'
import { clock, duration, plural } from '../utils/format'
import CourseSearch from '../components/CourseSearch.vue'
import CourseList from '../components/CourseList.vue'
import Preferences from '../components/Preferences.vue'
import WeekGrid from '../components/WeekGrid.vue'
import MiniWeek from '../components/MiniWeek.vue'
import SchedulePanel from '../components/SchedulePanel.vue'
import Icon from '../components/Icon.vue'
defineEmits(['navigate'])
const planner = usePlanner()
const pane = ref('week')
const strip = ref(null)
const shownCount = ref(20)
watch(() => planner.result, () => { shownCount.value = 20 })
watch(() => planner.selectedIndex, async i => { if (i >= shownCount.value) shownCount.value = i + 10; await nextTick(); strip.value?.children[i]?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' }) })
const diagnosis = computed(() => planner.result?.diagnosis)
const summary = computed(() => {
  const r = planner.result
  if (!r?.schedules.length) return ''
  return r.complete ? `${plural(r.total, 'schedule')} found` : `Top ${r.schedules.length} of many`
})
const addBlock = b => planner.setPreferences({ blocks: [...planner.preferences.blocks, b] })
const removeBlock = b => planner.setPreferences({ blocks: planner.preferences.blocks.filter(x => !(x.day === b.day && x.start === b.start && x.end === b.end)) })
</script>

<template>
  <div class="build" :class="{ solo: !planner.selected }" :data-pane="pane">
    <div class="switch seg no-print" role="group" aria-label="Show"><button :aria-pressed="pane === 'setup'" @click="pane = 'setup'">Courses</button><button :aria-pressed="pane === 'week'" @click="pane = 'week'">Week</button><button :aria-pressed="pane === 'detail'" @click="pane = 'detail'">Details</button></div>

    <aside class="setup scroll no-print"><CourseSearch /><CourseList /><Preferences /></aside>

    <section class="center" aria-label="Schedules">
      <template v-if="planner.schedules.length">
        <div class="bar no-print"><span class="row"><strong>{{ summary }}</strong><span v-if="planner.solving" class="spin" /></span>
          <span class="row"><button class="btn icon sm" aria-label="Previous schedule" :disabled="planner.selectedIndex === 0" @click="planner.step(-1)"><Icon name="left" /></button><span class="small muted">{{ planner.selectedIndex + 1 }} / {{ planner.schedules.length }}</span><button class="btn icon sm" aria-label="Next schedule" :disabled="planner.selectedIndex >= planner.schedules.length - 1" @click="planner.step(1)"><Icon name="right" /></button></span></div>
        <div ref="strip" class="strip scroll no-print" role="listbox" aria-label="Ranked schedules">
          <button v-for="(s, i) in planner.schedules.slice(0, shownCount)" :key="s.id" role="option" :aria-selected="s.id === planner.selected?.id" :aria-label="`Schedule ${i + 1}, score ${Math.round(s.score)}, ${plural(s.facts.days, 'day')}`" @click="planner.select(s.id)">
            <MiniWeek :sections="planner.sectionsOf(s)" :color-of="planner.color" /><span class="cap"><b>{{ Math.round(s.score) }}</b><span>{{ s.facts.days }}d {{ s.facts.earliest == null ? '' : `${clock(s.facts.earliest)}–${clock(s.facts.latest)}` }}</span><Icon v-if="planner.isSaved(s)" name="star" :size="12" /></span></button>
          <button v-if="planner.schedules.length > shownCount" class="more" @click="shownCount += 20">Show more</button>
        </div>
        <div class="grid scroll"><WeekGrid :sections="planner.selectedSections" :color-of="planner.color" :blocks="planner.preferences.blocks" :highlight="planner.hoverCode" :status-of="planner.statusOf" @add-block="addBlock" @remove-block="removeBlock" @open="c => planner.focusCode = c" /></div>
      </template>

      <div v-else-if="!planner.choices.length" class="empty">
        <h2>Plan {{ planner.termInfo?.label ?? 'your term' }}</h2><p>Add the courses you want on the left. Every conflict-free schedule appears here, ranked, with live seat counts from UCR.</p>
        <button class="btn" @click="$emit('navigate', 'explore')">Browse open classes</button>
      </div>
      <div v-else-if="diagnosis" class="diag scroll"><h2>No schedule fits all of this</h2>
        <ul><li v-for="m in diagnosis.messages" :key="m">{{ m }}</li></ul>
        <template v-if="diagnosis.fixes.length"><h3>Any one of these works</h3><div class="fixes"><button v-for="f in diagnosis.fixes" :key="f.label" class="btn" @click="planner.applyFix(f.patch)">{{ f.label }}</button></div></template>
        <p v-else class="muted">No single change fixes it. Try loosening two preferences or making a course optional.</p>
      </div>
      <div v-else class="empty"><template v-if="planner.solving || planner.loading.size"><span class="spin" /><p>Reading live sections from UCR</p></template><p v-else>{{ planner.error ? 'Schedules will appear once UCR data loads.' : 'None of these courses are offered this term.' }}</p></div>
    </section>

    <SchedulePanel class="detail" />
  </div>
</template>

<style scoped>
.build { height: 100%; display: grid; grid-template-columns: 320px minmax(0, 1fr) 340px; } .build.solo { grid-template-columns: 320px minmax(0, 1fr); } .switch { display: none; }
.setup { background: var(--surface); border-right: 1px solid var(--line); padding: 14px 14px 32px; display: flex; flex-direction: column; gap: 12px; } .center { display: flex; flex-direction: column; min-width: 0; min-height: 0; padding: 10px 14px 14px; gap: 8px; } .bar { display: flex; justify-content: space-between; align-items: center; min-height: 30px; }
.strip { display: flex; gap: 8px; flex: none; padding: 3px 3px 8px; margin: 0 -3px; } .strip > button { flex: 0 0 122px; border: 1px solid var(--line); border-radius: 9px; background: var(--surface); padding: 7px 7px 5px; cursor: pointer; text-align: left; } .strip > button:hover { border-color: var(--ink-3); } .strip > [aria-selected='true'] { border-color: var(--gold); box-shadow: 0 0 0 2px var(--gold); } .cap { display: flex; gap: 6px; align-items: baseline; font-size: 11.500px; color: var(--ink-2); margin-top: 5px; white-space: nowrap; } .cap b { font-size: 13px; color: var(--ink); } .cap svg { color: var(--gold); fill: var(--gold); align-self: center; } .strip > .more { text-align: center; color: var(--ink-2); font-size: 12.500px; }
.grid { flex: 1; min-height: 0; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; } .diag { max-width: 620px; margin: auto; padding: 24px; display: flex; flex-direction: column; gap: 14px; } .diag h2 { font-size: 19px; } .diag ul { display: flex; flex-direction: column; gap: 6px; list-style: disc; padding-left: 18px; color: var(--ink-2); } .fixes { display: flex; flex-wrap: wrap; gap: 8px; } .fixes .btn { white-space: normal; text-align: left; } .center > .empty { margin: auto; }
@media (max-width: 1180px) { .build, .build.solo { grid-template-columns: 300px minmax(0, 1fr); grid-template-rows: auto 1fr; } .switch { display: flex; grid-column: 2; margin: 10px 14px 0; } .switch button:first-child { display: none; } .setup { grid-row: 1 / 3; } .center, .detail { grid-column: 2; grid-row: 2; } .build[data-pane='detail'] .center { display: none; } .build:not([data-pane='detail']) .detail { display: none; } }
@media (max-width: 720px) { .build, .build.solo { grid-template-columns: minmax(0, 1fr); } .switch { grid-column: 1; } .switch button:first-child { display: block; } .setup, .center, .detail { grid-column: 1; grid-row: 2; } .setup { border: 0; } .build:not([data-pane='setup']) .setup { display: none; } .build[data-pane='setup'] .center { display: none; } }
@media print { .build { display: block; height: auto; } .grid { height: 620px; border-color: #ccc; } .center { padding: 0; } }
</style>
