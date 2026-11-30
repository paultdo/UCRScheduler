<script setup>
import { computed, onUnmounted, ref } from 'vue'
import { DAY_SHORT, clock, duration, placeText, prettyCode, range } from '../utils/format'
import { blocksOf } from '../utils/plan'
const props = defineProps({ sections: { type: Array, default: () => [] }, colorOf: Function, blocks: { type: Array, default: () => [] }, ghost: { type: Array, default: () => [] }, readonly: Boolean, highlight: String, statusOf: Function })
const emit = defineEmits(['add-block', 'remove-block', 'open'])

const events = computed(() => blocksOf(props.sections))
const ghosts = computed(() => blocksOf(props.ghost))
const shown = computed(() => [...events.value, ...ghosts.value, ...props.blocks])
const days = computed(() => { const max = Math.max(4, ...shown.value.map(e => e.day)); return Array.from({ length: max + 1 }, (_, i) => i) })
const from = computed(() => Math.min(480, Math.floor(Math.min(480, ...shown.value.map(e => e.start)) / 60) * 60))
const to = computed(() => Math.max(1080, Math.ceil(Math.max(1080, ...shown.value.map(e => e.end)) / 60) * 60))
const hours = computed(() => Array.from({ length: (to.value - from.value) / 60 }, (_, i) => from.value + i * 60))
const y = m => (m - from.value) / (to.value - from.value) * 100
const box = e => ({ top: `${y(e.start)}%`, height: `${y(e.end) - y(e.start)}%` })

/* Sections from different parts of term may share a slot, so lay overlaps side by side. */
const placed = computed(() => days.value.flatMap(day => {
  const list = events.value.filter(e => e.day === day).sort((a, b) => a.start - b.start), lanes = []
  const out = list.map(e => { let lane = lanes.findIndex(end => end <= e.start); if (lane < 0) lane = lanes.length; lanes[lane] = e.end; return { ...e, lane } })
  return out.map(e => ({ ...e, lanes: out.filter(o => o.start < e.end && e.start < o.end).reduce((n, o) => Math.max(n, o.lane + 1), 1) }))
}))
const style = e => ({ ...box(e), left: `calc(${e.lane / e.lanes * 100}% + 2px)`, width: `calc(${100 / e.lanes}% - 4px)`, '--c': `var(--c${props.colorOf(e.section.code)})`, '--cs': `var(--c${props.colorOf(e.section.code)}s)`, '--ct': `var(--c${props.colorOf(e.section.code)}t)` })
const label = e => `${prettyCode(e.section.code)} ${e.section.type} ${e.section.section}, ${DAY_SHORT[e.day]} ${range(e.start, e.end)}, ${placeText(e.meeting)}`
const kind = t => ({ Lecture: 'Lec', Discussion: 'Dis', Laboratory: 'Lab', Seminar: 'Sem' })[t] ?? t
const arranged = computed(() => props.sections.filter(s => s.meetings.every(m => m.start == null)))

const draft = ref(null)
let column
const at = e => { const r = column.getBoundingClientRect(); return Math.max(from.value, Math.min(to.value, Math.round((from.value + (e.clientY - r.top) / r.height * (to.value - from.value)) / 30) * 30)) }
function down(e, day) {
  if (props.readonly || e.button || e.pointerType === 'touch' || e.target !== e.currentTarget) return
  column = e.currentTarget
  const start = at(e)
  draft.value = { day, anchor: start, start, end: start }
  window.addEventListener('pointermove', move); window.addEventListener('pointerup', up, { once: true })
}
function move(e) { const m = at(e), d = draft.value; draft.value = { ...d, start: Math.min(d.anchor, m), end: Math.max(d.anchor, m) } }
function up() { window.removeEventListener('pointermove', move); const d = draft.value; draft.value = null; if (d && d.end > d.start) emit('add-block', { day: d.day, start: d.start, end: d.end }) }
onUnmounted(() => window.removeEventListener('pointermove', move))
</script>

<template>
  <div class="week" :style="{ '--hours': hours.length, '--days': days.length }">
    <div class="head"><span /><span v-for="d in days" :key="d">{{ DAY_SHORT[d] }}</span></div>
    <div class="body">
      <div class="axis"><span v-for="h in hours" :key="h" :style="{ top: `${y(h)}%` }">{{ clock(h) }}</span></div>
      <div v-for="d in days" :key="d" class="col" :class="{ edit: !readonly }" @pointerdown="down($event, d)">
        <button v-for="(b, i) in blocks.filter(b => b.day === d)" :key="`b${i}`" class="busy" :style="box(b)" :disabled="readonly" :aria-label="`Busy ${DAY_SHORT[d]} ${range(b.start, b.end)}. Remove`" title="Remove busy time" @click="emit('remove-block', b)"><span>Busy</span></button>
        <div v-for="(g, i) in ghosts.filter(g => g.day === d)" :key="`g${i}`" class="ghost" :style="{ ...box(g), '--c': `var(--c${colorOf(g.section.code)})` }" />
        <button v-for="e in placed.filter(e => e.day === d)" :key="`${e.section.crn}-${e.start}`" class="ev" :class="{ dim: highlight && highlight !== e.section.code, short: e.end - e.start < 65 }" :style="style(e)" :aria-label="label(e)" :title="label(e)" @click="emit('open', e.section.code)">
          <b>{{ prettyCode(e.section.code) }}</b><span class="k">{{ kind(e.section.type) }} {{ e.section.section }}</span><span class="t">{{ range(e.start, e.end) }}<template v-if="e.end - e.start < 65 && placeText(e.meeting)">, {{ placeText(e.meeting) }}</template></span><span class="p">{{ placeText(e.meeting) }}</span>
          <i v-if="statusOf && !['open', 'enrolled'].includes(statusOf(e.section))" class="flag" :class="statusOf(e.section)" />
        </button>
        <div v-if="draft?.day === d && draft.end > draft.start" class="busy draft" :style="box(draft)"><span>{{ range(draft.start, draft.end) }} · {{ duration(draft.end - draft.start) }}</span></div>
      </div>
    </div>
    <p v-if="arranged.length" class="arr small muted">No set time: {{ arranged.map(s => `${prettyCode(s.code)} ${s.type} ${s.section}`).join(', ') }}</p>
  </div>
</template>

<style scoped>
.week { display: flex; flex-direction: column; min-height: calc(var(--hours) * 34px + 30px); height: 100%; } .head, .body { display: grid; grid-template-columns: 40px repeat(var(--days), minmax(0, 1fr)); } .head { border-bottom: 1px solid var(--line); flex: none; } .head span { text-align: center; padding: 6px 0; font-size: 12.500px; font-weight: 560; color: var(--ink-2); }
.body { flex: 1; min-height: calc(var(--hours) * 34px); } .axis { position: relative; } .axis span { position: absolute; right: 6px; transform: translateY(-50%); font-size: 11px; color: var(--ink-3); } .axis span:first-child { transform: none; }
.col { position: relative; border-left: 1px solid var(--line-2); background: repeating-linear-gradient(to bottom, var(--line-2) 0 1px, transparent 1px calc(100% / var(--hours))); } .col.edit { cursor: crosshair; }
.ev { position: absolute; overflow: hidden; display: flex; flex-direction: column; align-items: flex-start; text-align: left; border: 0; border-radius: 6px; padding: 4px 7px; background: var(--cs); color: var(--ct); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--c) 45%, transparent); cursor: pointer; font-size: 11.500px; line-height: 1.3; transition: opacity .15s, box-shadow .15s; } .ev:hover { box-shadow: inset 0 0 0 2px var(--c); z-index: 2; } .ev.dim { opacity: .32; } .ev b { font-weight: 650; font-size: 12px; } .ev > span { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .ev.short { padding-top: 2px; line-height: 1.22; } .ev.short .k, .ev.short .p { display: none; } .flag { position: absolute; top: 5px; right: 5px; width: 8px; height: 8px; border-radius: 2px; background: var(--bad); } .flag.waitlist, .flag.reserved_only { background: var(--gold); } .flag.unknown { background: var(--ink-3); }
.busy { position: absolute; left: 2px; right: 2px; border: 1px dashed var(--ink-3); border-radius: 6px; background: repeating-linear-gradient(135deg, var(--line-2) 0 4px, transparent 4px 9px), var(--sunken); color: var(--ink-2); font-size: 11.500px; text-align: left; padding: 3px 7px; cursor: pointer; display: flex; } .busy:hover { border-color: var(--bad); } .draft { pointer-events: none; border-color: var(--blue); }
.ghost { position: absolute; left: 2px; right: 2px; border: 2px dashed var(--c); border-radius: 6px; pointer-events: none; z-index: 3; background: color-mix(in srgb, var(--c) 14%, transparent); } .arr { padding: 8px; border-top: 1px solid var(--line-2); }
@media (max-width: 720px) { .head, .body { grid-template-columns: 30px repeat(var(--days), minmax(0, 1fr)); } .ev { padding: 3px 4px; font-size: 10.500px; } .ev b { font-size: 10.500px; } .ev .k, .ev .p { display: none; } }
</style>
