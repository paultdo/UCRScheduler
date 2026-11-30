<script setup>
import { computed, ref } from 'vue'
import { usePlanner } from '../stores/planner'
import { useLive } from '../stores/live'
import { toast } from '../stores/toast'
import { DAY_SHORT, clock, dateText, duration, meetingText, metricNames, placeText, plural, prettyCode, range, unitText } from '../utils/format'
import { download, planText, toIcs } from '../utils/plan'
import Icon from './Icon.vue'
import RatingChip from './RatingChip.vue'
import SeatBar from './SeatBar.vue'
import StatusPill from './StatusPill.vue'
const planner = usePlanner(), live = useLive()
const s = computed(() => planner.selected)
const groups = computed(() => s.value.options.map(o => ({ ...o, sections: o.crns.map(c => planner.sections[c]).filter(Boolean) })))
const watching = computed(() => s.value.crns.every(c => live.watches.has(c)))
const enrolledCrns = computed(() => planner.choices.flatMap(c => c.enrolled))
const register = computed(() => planner.selectedSections.filter(x => !enrolledCrns.value.includes(x.crn)))
const copied = ref(null)
async function copy(what, text) { try { await navigator.clipboard.writeText(text); copied.value = what; setTimeout(() => { copied.value = null }, 1800) } catch { toast('The browser blocked copying. Select the CRNs and copy them by hand.', 'bad') } }
const label = computed(() => `${planner.termInfo?.label ?? ''} schedule`)
const ics = () => download(`ucr-${planner.term}.ics`, toIcs(planner.selectedSections, s.value.finals, label.value), 'text/calendar')
const finals = computed(() => [...s.value.finals].sort((a, b) => a.date.localeCompare(b.date) || a.start - b.start))
const headline = { open: 'Every section has open seats', waitlist: 'Needs a waitlist', reserved: 'Needs reserved seats', full: 'Includes full sections', unknown: 'Seat counts need a refresh' }
const tone = { open: 'good', waitlist: 'warn', reserved: 'warn', full: 'bad', unknown: 'mute' }
const print = () => window.print()
</script>

<template>
  <aside v-if="s" class="panel-r scroll" aria-label="Selected schedule">
    <div class="top">
      <div class="row spread"><span class="pill" :class="tone[s.status]">{{ headline[s.status] }}</span><span class="score" :title="'Match with your preferences, out of 100'"><b>{{ Math.round(s.score) }}</b><span class="muted small">/100</span></span></div>
      <dl class="facts"><div><dt>Units</dt><dd>{{ unitText(s.facts.units).replace(/ units?/, '') }}</dd></div><div><dt>Days</dt><dd>{{ s.facts.days }}</dd></div><div><dt>Hours</dt><dd>{{ s.facts.earliest == null ? 'Any' : `${clock(s.facts.earliest)}–${clock(s.facts.latest)}` }}</dd></div><div><dt>Gaps/wk</dt><dd>{{ duration(s.facts.gap) }}</dd></div><div><dt>Profs</dt><dd>{{ s.facts.rating == null ? 'n/a' : s.facts.rating.toFixed(1) }}</dd></div></dl>
      <details class="no-print"><summary>Why this score</summary><div v-for="(v, k) in s.parts" :key="k" v-show="planner.weights[k] > 0" class="part"><span>{{ metricNames[k] }}</span><span class="pt"><i :style="{ width: `${v * 100}%` }" /></span><span class="small muted">{{ Math.round(v * 100) }}</span></div></details>
      <div class="acts no-print">
        <button class="btn primary" @click="copy('crns', register.map(x => x.crn).join(', '))"><Icon :name="copied === 'crns' ? 'check' : 'copy'" />{{ copied === 'crns' ? 'Copied' : `Copy ${plural(register.length, 'CRN')}` }}</button>
        <button class="btn" :class="{ on: planner.isSaved(s) }" @click="planner.savePlan()"><Icon name="star" />{{ planner.isSaved(s) ? 'Saved' : 'Save' }}</button>
        <button class="btn" :class="{ on: watching }" :aria-pressed="watching" @click="live.toggle(s.crns.filter(c => watching || !live.watches.has(c)))"><Icon name="bell" />{{ watching ? 'Watching' : 'Watch' }}</button>
      </div>
      <div class="acts min no-print"><button class="btn ghost sm" @click="ics"><Icon name="calendar" :size="14" />Calendar file</button><button class="btn ghost sm" @click="copy('link', planner.shareUrl())"><Icon name="link" :size="14" />{{ copied === 'link' ? 'Link copied' : 'Share' }}</button><button class="btn ghost sm" @click="copy('text', planText(planner.selectedSections, label))"><Icon name="copy" :size="14" />{{ copied === 'text' ? 'Copied' : 'Text' }}</button><button class="btn ghost sm" @click="print"><Icon name="print" :size="14" />Print</button></div>
    </div>

    <div v-for="g in groups" :key="g.code" class="course" @mouseenter="planner.hoverCode = g.code" @mouseleave="planner.hoverCode = null">
      <div class="row spread"><span class="row"><span class="swatch" :style="{ background: `var(--c${planner.color(g.code)})` }" /><strong>{{ prettyCode(g.code) }}</strong><StatusPill :status="g.status" /></span><button class="btn ghost sm no-print" @click="planner.focusCode = g.code">Change</button></div>
      <div v-for="x in g.sections" :key="x.crn" class="sec">
        <div class="row spread"><span><b>{{ x.type }} {{ x.section }}</b> <span class="mono muted">{{ x.crn }}</span></span><StatusPill v-if="g.sections.length > 1 && planner.statusOf(x) !== g.status" :status="planner.statusOf(x)" /></div>
        <p v-for="(m, i) in x.meetings" :key="i" class="small">{{ meetingText(m) }} <span class="muted">{{ placeText(m) }}</span></p>
        <RatingChip v-if="x.instructors.length || x.type === 'Lecture'" class="small" :section="x" /><SeatBar :section="x" />
      </div>
      <p v-if="g.alternates.length" class="small muted">{{ plural(g.alternates.length, 'other same-time option') }}</p>
    </div>

    <div v-if="s.facts.tight.length" class="course"><h3>Tight walks</h3><p v-for="(t, i) in s.facts.tight" :key="i" class="small">{{ DAY_SHORT[t.day] }}: {{ t.minutes }} min from {{ t.from }} to {{ t.to }}</p></div>
    <div class="course"><h3>Final exams</h3>
      <p v-for="f in finals" :key="f.code + f.date" class="small row spread"><strong>{{ prettyCode(f.code) }}</strong><span>{{ dateText(f.date) }}, {{ range(f.start, f.end) }}</span></p>
      <p v-if="!finals.length" class="small muted">The registrar's matrix doesn't list these meeting times.</p><p v-if="s.facts.finals_max > 1" class="small warn">{{ s.facts.finals_max }} finals on one day</p>
      <p class="small muted">From the <a href="https://registrar.ucr.edu/registering/plan-for-final-exams" target="_blank" rel="noopener noreferrer">registrar's matrix</a>. Confirm in R'Web.</p></div>
    <div v-if="planner.warnings.length || (planner.result && !planner.result.complete)" class="course"><p v-for="w in planner.warnings" :key="w" class="note warn">{{ w }}</p><p v-if="!planner.result.complete" class="small muted">There are too many combinations to check every one, so these are the best found by a guided search.</p></div>
  </aside>
</template>

<style scoped>
.panel-r { background: var(--surface); border-left: 1px solid var(--line); padding-bottom: 24px; } .top { padding: 13px 14px; display: flex; flex-direction: column; gap: 11px; position: sticky; top: 0; background: var(--surface); z-index: 4; border-bottom: 1px solid var(--line); } .score b { font-size: 22px; font-weight: 640; letter-spacing: -.02em; }
.facts { display: grid; grid-template-columns: auto auto 1.400fr auto auto; gap: 4px 12px; } dt { font-size: 11.500px; color: var(--ink-3); } dd { font-weight: 600; font-size: 13.500px; white-space: nowrap; } summary { font-size: 12.500px; color: var(--ink-2); cursor: pointer; } .part { display: grid; grid-template-columns: 120px 1fr 26px; gap: 8px; align-items: center; font-size: 12.500px; margin-top: 4px; } .pt { height: 5px; background: var(--line-2); border-radius: 3px; overflow: hidden; } .pt i { display: block; height: 100%; background: var(--blue); }
.acts { display: flex; gap: 6px; } .acts .primary { flex: 1; } .acts.min { gap: 0; margin: -5px -8px -6px; justify-content: space-between; } .course { padding: 12px 14px; border-bottom: 1px solid var(--line-2); display: flex; flex-direction: column; gap: 9px; } .sec { display: flex; flex-direction: column; gap: 3px; padding-left: 18px; } .sec b { font-weight: 560; } .course > .small { padding-left: 18px; } .course h3 + p, .course > p.row { padding-left: 0; } h3 ~ p { padding-left: 0 !important; }
@media print { .panel-r { border: 0; overflow: visible; } .top { position: static; } }
</style>
