<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { api } from '../api'
import { usePlanner } from '../stores/planner'
import { useLive } from '../stores/live'
import { dateText, meetingText, person, placeText, plural, prettyCode, range, titleCase, unitText } from '../utils/format'
import { bundleStatus, conflictsWith } from '../utils/plan'
import Icon from './Icon.vue'
import MiniWeek from './MiniWeek.vue'
import RatingChip from './RatingChip.vue'
import SeatBar from './SeatBar.vue'
import StatusPill from './StatusPill.vue'
const planner = usePlanner(), live = useLive()
const course = computed(() => planner.courses[planner.focusCode])
const choice = computed(() => planner.choice(planner.focusCode))
const current = computed(() => planner.selected?.options.find(o => o.code === planner.focusCode)?.crns ?? [])
const others = computed(() => planner.selectedSections.filter(s => s.code !== planner.focusCode))
const view = ref('options'), info = ref(null), infoError = ref(null), past = ref(null), closeBtn = ref(null), fitsOnly = ref(false), limit = ref(40)

const rank = { open: 0, enrolled: 0, waitlist: 1, reserved_only: 2, waitlist_full: 3, closed: 4, unknown: 5 }
const options = computed(() => (course.value?.bundles ?? []).map(crns => {
  const sections = crns.map(c => planner.sections[c]).filter(Boolean)
  return { crns, key: crns.join('-'), sections, status: bundleStatus(sections.map(planner.statusOf)), clash: conflictsWith(sections, others.value),
    seats: Math.min(...sections.map(s => planner.seatsOf(s) ?? 0)), current: crns.length === current.value.length && crns.every(c => current.value.includes(c)) }
}).sort((a, b) => b.current - a.current || a.clash.length - b.clash.length || rank[a.status] - rank[b.status] || b.seats - a.seats))
const visible = computed(() => options.value.filter(o => !fitsOnly.value || !o.clash.length))
const byType = computed(() => { const m = new Map(); for (const s of course.value?.sections ?? []) m.set(s.type, [...(m.get(s.type) ?? []), s]); return [...m].sort((a, b) => (b[0] === 'Lecture') - (a[0] === 'Lecture')) })
const pinned = computed(() => choice.value && (choice.value.locked.length || choice.value.enrolled.length || choice.value.banned.length))
const people = computed(() => [...new Map((course.value?.sections ?? []).filter(s => s.rating || s.instructors.length).map(s => [s.instructors[0], s])).values()].filter(s => s.instructors.length))

watch(() => planner.focusCode, async code => {
  view.value = 'options'; info.value = past.value = infoError.value = null; limit.value = 40
  if (code) { await nextTick(); closeBtn.value?.focus() }
})
watch(view, async v => {
  const code = planner.focusCode, term = planner.term
  if (v !== 'about' || info.value || !course.value?.sections.length) return
  const primary = course.value.sections.find(s => s.type === 'Lecture') ?? course.value.sections[0]
  const [a, b] = await Promise.allSettled([api.section(term, primary.crn), api.past(term, code)])
  if (code !== planner.focusCode) return
  if (a.status === 'fulfilled') info.value = a.value; else infoError.value = a.reason.message
  past.value = b.status === 'fulfilled' ? b.value.past : []
})
function use(o) { planner.lockBundle(planner.focusCode, o.crns); planner.focusCode = null }
</script>

<template>
  <Transition name="d"><div v-if="course && choice" class="shade no-print" @click.self="planner.focusCode = null" @keydown.esc="planner.focusCode = null">
    <section class="drawer" role="dialog" aria-modal="true" :aria-label="`${prettyCode(course.code)} sections`">
      <header><div class="row spread"><div class="row"><span class="swatch" :style="{ background: `var(--c${choice.color})` }" /><h2>{{ prettyCode(course.code) }}</h2><span class="muted">{{ unitText(course.units) }}</span></div><button ref="closeBtn" class="btn ghost icon" aria-label="Close" @click="planner.focusCode = null"><Icon name="x" /></button></div>
        <p class="title">{{ titleCase(course.title) }}</p>
        <div class="seg" role="group" aria-label="Show"><button :aria-pressed="view === 'options'" @click="view = 'options'">Options ({{ options.length }})</button><button :aria-pressed="view === 'sections'" @click="view = 'sections'">All sections ({{ course.sections.length }})</button><button :aria-pressed="view === 'about'" @click="view = 'about'">About</button></div>
        <div class="row wrap spread"><label class="check"><input type="checkbox" :checked="choice.reserved_ok" @change="planner.update(course.code, { reserved_ok: $event.target.checked })" /><span>I can use reserved seats here</span></label><label v-if="view === 'options'" class="check"><input type="checkbox" v-model="fitsOnly" /><span>Fits only</span></label><button v-if="pinned" class="btn sm" @click="planner.clearPins(course.code)">Clear locks</button></div>
      </header>

      <div class="scroll content">
        <ul v-if="view === 'options'" class="opts">
          <li v-for="o in visible.slice(0, limit)" :key="o.key" :class="{ cur: o.current }">
            <MiniWeek :sections="o.sections" :color-of="planner.color" :height="64" class="mini" />
            <div class="grow stack t"><div class="row wrap"><StatusPill :status="o.status" /><span v-if="o.current" class="pill plain info">In this schedule</span><span v-else-if="o.clash.length" class="small bad">Conflicts with {{ o.clash.map(prettyCode).join(', ') }}</span></div>
              <div v-for="s in o.sections" :key="s.crn" class="line"><span class="small"><b>{{ s.type }} {{ s.section }}</b> {{ s.meetings.map(meetingText).join(', ') }}</span><SeatBar :section="s" compact /></div><RatingChip class="small" :section="o.sections.find(s => s.type === 'Lecture') ?? o.sections[0]" /></div>
            <button class="btn sm" :disabled="o.current && choice.locked.length > 0" @click="use(o)">{{ o.current ? (choice.locked.length ? 'Locked' : 'Lock') : 'Use' }}</button>
          </li>
          <li v-if="!visible.length" class="muted">{{ options.length ? 'No option fits around the rest of this schedule.' : 'UCR lists no complete set of sections for this course.' }}</li>
          <li v-if="visible.length > limit" class="none"><button class="btn" @click="limit += 40">Show {{ Math.min(40, visible.length - limit) }} more</button></li>
        </ul>

        <template v-else-if="view === 'sections'"><div v-for="[type, list] in byType" :key="type" class="type"><h3>{{ type }}</h3>
          <div v-for="s in list" :key="s.crn" class="sect" :class="{ off: choice.banned.includes(s.crn) }"><div class="row spread wrap"><span><b>{{ s.section }}</b> <span class="mono muted">{{ s.crn }}</span></span><StatusPill :status="planner.statusOf(s)" /></div>
            <p v-for="(m, i) in s.meetings" :key="i" class="small">{{ meetingText(m) }} <span class="muted">{{ placeText(m) }}</span></p><RatingChip class="small" :section="s" /><SeatBar :section="s" />
            <p v-if="s.reserved_capacity" class="small muted">{{ s.reserved_open }} of {{ s.reserved_capacity }} reserved seats open</p><p v-if="s.wait_capacity" class="small muted">Waitlist: {{ s.waiting }} waiting, {{ plural(Math.max(0, s.wait_room ?? 0), 'spot') }} left</p><p v-if="s.final" class="small muted">Final {{ dateText(s.final.date) }}, {{ range(s.final.start, s.final.end) }}</p>
            <div class="row wrap pins"><button class="btn sm" :class="{ on: choice.locked.includes(s.crn) }" :aria-pressed="choice.locked.includes(s.crn)" @click="planner.toggleIn(course.code, 'locked', s.crn)"><Icon name="lock" :size="13" />Lock</button><button class="btn sm" :class="{ on: choice.enrolled.includes(s.crn) }" :aria-pressed="choice.enrolled.includes(s.crn)" @click="planner.toggleIn(course.code, 'enrolled', s.crn)"><Icon name="check" :size="13" />Enrolled</button><button class="btn sm" :class="{ on: choice.banned.includes(s.crn) }" :aria-pressed="choice.banned.includes(s.crn)" @click="planner.toggleIn(course.code, 'banned', s.crn)"><Icon name="ban" :size="13" />Avoid</button><button class="btn sm" :class="{ on: live.watches.has(s.crn) }" :aria-pressed="live.watches.has(s.crn)" @click="live.toggle(s.crn)"><Icon name="bell" :size="13" />Watch</button></div></div></div></template>

        <div v-else class="about stack">
          <template v-if="info"><p>{{ info.description }}</p><template v-for="[k, l] in [['prerequisites', 'Prerequisites'], ['corequisites', 'Corequisites'], ['restrictions', 'Restrictions'], ['fees', 'Fees']]" :key="k"><template v-if="info[k]"><h3>{{ l }}</h3><p class="pre small">{{ info[k] }}</p></template></template><p v-if="!info.restrictions" class="small muted">UCR lists no enrollment restrictions.</p></template><p v-else-if="infoError" class="note bad">{{ infoError }}</p><div v-else class="row"><span class="spin" /> Loading from UCR</div>
          <template v-if="people.length"><h3>Instructors</h3><div v-for="s in people" :key="s.instructors[0]" class="row wrap spread"><RatingChip :section="s" detail class="small" /><label class="small row">Your rating<input class="field sm num" type="number" min="1" max="5" step="0.1" placeholder="1–5" :value="planner.ratings[s.instructors[0]] ?? ''" :aria-label="`Your rating for ${person(s.instructors[0])}`" @change="planner.setRating(s.instructors[0], $event.target.value)" /></label></div></template>
          <template v-if="past?.length"><h3>How full it got before</h3><div class="table-wrap"><table><thead><tr><th>Term</th><th>Filled</th><th>Waiting</th><th>Instructors</th></tr></thead><tbody><tr v-for="p in past" :key="p.term"><td>{{ p.label }}</td><td><b :class="p.enrolled >= p.capacity * .95 ? 'bad' : ''">{{ Math.round(p.enrolled / Math.max(p.capacity, 1) * 100) }}%</b> <span class="muted">{{ p.enrolled }}/{{ p.capacity }}</span></td><td>{{ p.waiting }}</td><td class="small">{{ p.instructors.map(person).join(', ') }}</td></tr></tbody></table></div></template>
        </div>
      </div>
    </section>
  </div></Transition>
</template>

<style scoped>
.shade { position: fixed; inset: 0; background: rgb(8 14 28 / .38); z-index: 40; display: flex; justify-content: flex-end; } .drawer { width: min(560px, 100%); height: 100%; background: var(--surface); box-shadow: var(--shadow); display: flex; flex-direction: column; } header { padding: 13px 16px 12px; border-bottom: 1px solid var(--line); display: flex; flex-direction: column; gap: 9px; } .title { color: var(--ink-2); margin-top: -6px; } .content { flex: 1; padding: 12px 16px 32px; }
.opts { display: flex; flex-direction: column; gap: 8px; } .opts li { display: flex; gap: 12px; align-items: center; border: 1px solid var(--line); border-radius: 9px; padding: 10px; } .opts .cur { border-color: var(--gold); box-shadow: 0 0 0 1px var(--gold); } .opts .none { border: 0; justify-content: center; } .mini { width: 92px !important; flex: none; background: var(--sunken); border-radius: 5px; } .t { gap: 5px; } .line { display: grid; grid-template-columns: minmax(0, 1fr) 132px; gap: 10px; align-items: center; } b { font-weight: 600; }
.type { margin-bottom: 18px; } .type > h3 { margin-bottom: 4px; } .sect { display: flex; flex-direction: column; gap: 3px; padding: 11px 0; border-bottom: 1px solid var(--line-2); } .sect.off > :not(.pins) { opacity: .45; } .pins { margin-top: 5px; gap: 5px; } .about { gap: 10px; } .about h3 { margin-top: 8px; } .pre { white-space: pre-line; } .num { width: 72px; }
.d-enter-active, .d-leave-active { transition: opacity .18s; } .d-enter-active .drawer, .d-leave-active .drawer { transition: transform .22s cubic-bezier(.2, .8, .3, 1); } .d-enter-from, .d-leave-to { opacity: 0; } .d-enter-from .drawer, .d-leave-to .drawer { transform: translateX(40px); }
@media (max-width: 560px) { .opts li { flex-wrap: wrap; } .mini { display: none; } .line { grid-template-columns: 1fr; gap: 2px; } }
</style>
