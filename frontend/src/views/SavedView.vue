<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { api } from '../api'
import Icon from '../components/Icon.vue'
import MiniWeek from '../components/MiniWeek.vue'
import StatusPill from '../components/StatusPill.vue'
import { ago, clockLong, duration, plural, prettyCode, STATUS, unitText } from '../utils/format'
import { bundleStatus, download, encodeShare, toIcs } from '../utils/plan'
import { useLive } from '../stores/live'
import { usePlanner } from '../stores/planner'
import { toast } from '../stores/toast'

const emit = defineEmits(['navigate'])
const planner = usePlanner(), live = useLive()
const current = computed(() => planner.saved.filter(p => p.term === planner.term))
const others = computed(() => planner.saved.filter(p => p.term !== planner.term))
const termLabel = code => planner.terms.find(t => t.code === code)?.label ?? code
const codesOf = plan => [...new Set(plan.sections.map(s => s.code))]
const key = plan => `${plan.term}-${plan.id}`

const fresh = reactive({}), gone = reactive(new Set()), checking = ref(false), checkError = ref(null)
async function check() {
  const term = planner.term, codes = [...new Set(current.value.flatMap(codesOf))]
  if (!codes.length || checking.value) return
  checking.value = true; checkError.value = null
  try {
    for (let i = 0; i < codes.length; i += 12) {
      const chunk = codes.slice(i, i + 12)
      const data = await api.courses({ term, codes: chunk, use_rmp: false })
      if (term !== planner.term) return
      const found = new Set()
      for (const c of data.courses) for (const s of c.sections) { fresh[s.crn] = s; found.add(s.crn) }
      for (const p of current.value) for (const s of p.sections) if (chunk.includes(s.code)) found.has(s.crn) ? gone.delete(s.crn) : gone.add(s.crn)
    }
  } catch (e) { checkError.value = e.message } finally { checking.value = false }
}
watch(() => [planner.term, current.value.length], check, { immediate: true })
watch(() => planner.refreshedAt, () => { for (const p of current.value) for (const s of p.sections) if (planner.sections[s.crn]?.updated_at > (fresh[s.crn]?.updated_at ?? 0)) fresh[s.crn] = planner.sections[s.crn] })

const nowOf = s => fresh[s.crn] ?? null
const statusOf = s => gone.has(s.crn) ? 'closed' : planner.choice(s.code)?.enrolled.includes(s.crn) ? 'enrolled' : nowOf(s)?.status ?? 'unknown'
const planStatus = plan => plan.term !== planner.term ? null : bundleStatus(plan.sections.map(statusOf))
const RANK = { open: 0, waitlist: 1, reserved_only: 2, waitlist_full: 3, closed: 3 }
const moved = s => JSON.stringify(s.meetings.map(m => [m.days, m.start, m.end])) !== JSON.stringify(nowOf(s).meetings.map(m => [m.days, m.start, m.end]))
function changes(plan) {
  if (plan.term !== planner.term) return []
  return plan.sections.flatMap(s => {
    const label = `${prettyCode(s.code)} ${s.type} ${s.section}`
    if (gone.has(s.crn)) return [{ tone: 'bad', text: `${label} is no longer listed` }]
    const now = nowOf(s)
    if (!now) return []
    const list = [], before = RANK[s.status], after = RANK[now.status]
    if (before != null && after != null && after > before) list.push({ tone: 'bad', filled: true, text: `${label}: ${STATUS[s.status].label.toLowerCase()} when saved, now ${STATUS[now.status].label.toLowerCase()}` })
    if (before != null && after != null && after < before) list.push({ tone: 'good', text: `${label}: now ${STATUS[now.status].label.toLowerCase()}` })
    if (moved(s)) list.push({ tone: 'warn', text: `${label} changed meeting times` })
    return list
  })
}
const summary = plan => {
  const list = changes(plan), filled = list.filter(c => c.filled).length
  if (!plan.sections.some(nowOf)) return checking.value ? 'Checking seats' : 'Seats not checked'
  if (!list.length) return 'Same availability as when you saved it'
  if (filled) return `${plural(filled, 'section')} ${filled === 1 ? 'has' : 'have'} less room since you saved this`
  return plural(list.length, 'change') + ' since you saved this'
}
const worst = plan => { const t = changes(plan).map(c => c.tone); return t.includes('bad') ? 'bad' : t.includes('warn') ? 'warn' : t.length ? 'good' : 'muted' }

async function copy(text, done) { try { await navigator.clipboard.writeText(text); toast(done, 'good') } catch { toast('Copy was blocked by the browser.', 'bad') } }
const copyCrns = plan => copy(plan.crns.join(', '), `Copied ${plural(plan.crns.length, 'CRN')}`)
const share = plan => copy(`${location.origin}/#plan=${encodeShare({ v: 1, t: plan.term, c: codesOf(plan).map(c => [c, 1]), s: plan.crns })}`, 'Share link copied')
const ics = plan => download(`${plan.name.replace(/[^\w-]+/g, '-')}-${termLabel(plan.term).replace(/\W+/g, '-')}.ics`, toIcs(plan.sections, plan.finals ?? [], `${plan.name} ${termLabel(plan.term)}`), 'text/calendar')
const watchAll = plan => { const list = plan.crns.filter(c => !live.watches.has(c)); list.length ? live.toggle(list) : toast('Already watching every section in this plan.') }
async function openPlan(plan) {
  if (plan.term !== planner.term) await planner.setTerm(plan.term)
  for (const code of codesOf(plan)) {
    await planner.addCourse(code, { quiet: true })
    if (planner.choice(code)) planner.lockBundle(code, plan.sections.filter(s => s.code === code).map(s => s.crn))
  }
  const extra = planner.codes.filter(c => !codesOf(plan).includes(c))
  planner.select(plan.id)
  planner.loadCourses()
  emit('navigate', 'build')
  toast(extra.length ? `Opened ${plan.name}. ${extra.join(', ')} ${extra.length === 1 ? 'is' : 'are'} still in your course list too.` : `Opened ${plan.name} with its sections locked`, 'good')
}

const picked = reactive(new Set())
const compared = computed(() => planner.saved.filter(p => picked.has(key(p))))
function pick(plan) { const k = key(plan); if (picked.has(k)) picked.delete(k); else if (picked.size >= 4) toast('Compare up to four plans at once.'); else picked.add(k) }
watch(() => planner.saved.map(key).join(), () => { const live = new Set(planner.saved.map(key)); for (const k of [...picked]) if (!live.has(k)) picked.delete(k) })
const time = m => m == null ? 'None' : clockLong(m)
const seatRank = p => ({ open: 4, enrolled: 4, waitlist: 3, reserved_only: 2, waitlist_full: 1, closed: 1 })[planStatus(p)] ?? null
const ROWS = [
  { label: 'Score', value: p => p.score, text: p => Math.round(p.score), best: 'max' },
  { label: 'Units', value: () => null, text: p => unitText(p.facts.units) },
  { label: 'Days on campus', value: p => p.facts.days, text: p => p.facts.days, best: 'min' },
  { label: 'Earliest class', value: p => p.facts.earliest, text: p => time(p.facts.earliest), best: 'max' },
  { label: 'Latest finish', value: p => p.facts.latest, text: p => time(p.facts.latest), best: 'min' },
  { label: 'Time between classes', value: p => p.facts.gap, text: p => `${duration(p.facts.gap)} a week`, best: 'min' },
  { label: 'Average professor rating', value: p => p.facts.rating, text: p => p.facts.rating == null ? 'Unrated' : p.facts.rating.toFixed(1), best: 'max' },
  { label: 'Seats now', value: seatRank, text: p => STATUS[planStatus(p)]?.label ?? 'Not checked', best: 'max', status: true },
  { label: 'Most finals in one day', value: p => p.finals?.length ? p.facts.finals_max : null, text: p => p.finals?.length ? p.facts.finals_max : 'Unknown', best: 'min' },
  { label: 'CRNs', value: () => null, text: p => p.crns.join(', '), mono: true },
]
function isBest(row, plan) {
  if (!row.best) return false
  const values = compared.value.map(row.value).filter(v => v != null), v = row.value(plan)
  return v != null && values.length > 1 && new Set(values).size > 1 && v === Math[row.best](...values)
}
const facts = p => [unitText(p.facts.units), plural(p.facts.days, 'day'), p.facts.earliest == null ? 'No set times' : `${clockLong(p.facts.earliest)} to ${clockLong(p.facts.latest)}`, `${duration(p.facts.gap)} of gaps`, p.facts.rating == null ? 'Professors unrated' : `Professors ${p.facts.rating.toFixed(1)}`]
</script>

<template>
  <div class="view"><div class="view-inner">
    <div class="row spread wrap"><h2>Saved plans</h2><div v-if="current.length" class="row"><span class="small muted" aria-live="polite">{{ checking ? 'Checking seats' : '' }}</span><button class="btn sm" :disabled="checking" @click="check"><span v-if="checking" class="spin" /><Icon v-else name="refresh" :size="14" />Check seats</button></div></div>
    <p v-if="checkError" class="note warn">Couldn't check current seats. {{ checkError }}</p>
    <div v-if="!planner.saved.length" class="panel empty"><h2>No saved plans yet</h2><p>Save a schedule from Build to keep it as Plan A. Save a backup too, so you have one ready if a section fills before your appointment.</p><button class="btn primary" @click="emit('navigate', 'build')">Build a schedule</button></div>

    <section v-if="compared.length >= 2" class="panel cmp" aria-labelledby="cmp-h">
      <div class="row spread head"><h2 id="cmp-h">Compare</h2><button class="btn ghost sm" @click="picked.clear()">Close</button></div>
      <div class="table-wrap"><table><thead><tr><th scope="col"><span class="sr">Measure</span></th><th v-for="p in compared" :key="key(p)" scope="col" class="pname">{{ p.name }}</th></tr></thead>
        <tbody><tr v-for="row in ROWS" :key="row.label"><th scope="row">{{ row.label }}</th><td v-for="p in compared" :key="key(p)" :class="{ best: isBest(row, p), mono: row.mono }"><StatusPill v-if="row.status && planStatus(p)" :status="planStatus(p)" /><template v-else>{{ row.text(p) }}</template><span v-if="isBest(row, p)" class="sr"> (best)</span></td></tr></tbody></table></div>
    </section>
    <p v-else-if="picked.size === 1 && planner.saved.length > 1" class="note info">Check one more plan to compare them.</p>

    <div v-if="current.length" class="cards">
      <article v-for="p in current" :key="key(p)" class="panel card">
        <div class="row"><label class="sr" :for="`name-${key(p)}`">Plan name</label><input :id="`name-${key(p)}`" class="pn" :value="p.name" maxlength="40" @change="planner.renamePlan(p, $event.target.value); $event.target.value = p.name" @keydown.enter="$event.target.blur()">
          <StatusPill v-if="planStatus(p)" :status="planStatus(p)" /><label class="check small" :for="`cmp-${key(p)}`"><input :id="`cmp-${key(p)}`" type="checkbox" :checked="picked.has(key(p))" @click.prevent="pick(p)">Compare</label></div>
        <MiniWeek :sections="p.sections" :colorOf="c => p.colors?.[c] ?? 0" :height="92" />
        <ul class="legend"><li v-for="c in codesOf(p)" :key="c"><span class="swatch" :style="{ background: `var(--c${p.colors?.[c] ?? 0})` }" />{{ prettyCode(c) }}</li></ul>
        <p class="small muted">{{ facts(p).join(' · ') }}</p>
        <details v-if="changes(p).length" class="small chg"><summary :class="worst(p)">{{ summary(p) }}</summary><ul><li v-for="c in changes(p)" :key="c.text" :class="c.tone">{{ c.text }}</li></ul></details>
        <p v-else class="small muted">{{ summary(p) }}</p>
        <div class="row wrap acts"><button class="btn sm primary" @click="openPlan(p)">Open in planner</button><button class="btn sm" @click="copyCrns(p)"><Icon name="copy" :size="13" />CRNs</button><button class="btn sm" @click="watchAll(p)"><Icon name="bell" :size="13" />Watch all</button><button class="btn sm" @click="ics(p)"><Icon name="calendar" :size="13" />Calendar</button><button class="btn sm" @click="share(p)"><Icon name="link" :size="13" />Share</button><span class="grow" /><button class="btn sm ghost" :aria-label="`Delete ${p.name}`" @click="planner.removePlan(p)">Delete</button></div>
        <p class="small muted">Saved {{ ago(p.at) }}</p>
      </article>
    </div>
    <div v-else-if="others.length" class="panel empty"><h2>Nothing saved for {{ planner.termInfo?.label ?? 'this term' }}</h2><p>Plans from other terms are below.</p></div>

    <details v-if="others.length" class="panel others"><summary>{{ plural(others.length, 'plan') }} from other terms</summary>
      <ul><li v-for="p in others" :key="key(p)" class="row wrap"><strong>{{ p.name }}</strong><span class="muted small">{{ termLabel(p.term) }}</span><span class="small grow">{{ codesOf(p).map(prettyCode).join(', ') }}</span><label class="check small" :for="`cmp-${key(p)}`"><input :id="`cmp-${key(p)}`" type="checkbox" :checked="picked.has(key(p))" @click.prevent="pick(p)">Compare</label><button class="btn sm" @click="copyCrns(p)">Copy CRNs</button><button v-if="planner.terms.some(t => t.code === p.term)" class="btn sm" @click="openPlan(p)">Open</button><button class="btn sm ghost" :aria-label="`Delete ${p.name}`" @click="planner.removePlan(p)">Delete</button></li></ul></details>
  </div></div>
</template>

<style scoped>
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 340px), 1fr)); gap: 14px; align-items: start; } .card { padding: 14px; display: flex; flex-direction: column; gap: 9px; min-width: 0; }
.pn { flex: 1; min-width: 0; padding: 2px 6px; margin-left: -6px; border: 1px solid transparent; border-radius: 6px; background: none; font-weight: 620; font-size: 15px; } .pn:hover { border-color: var(--line); } .pn:focus { border-color: var(--blue); background: var(--sunken); outline: none; box-shadow: 0 0 0 1px var(--blue); }
.legend { display: flex; flex-wrap: wrap; gap: 3px 12px; font-size: 12.500px; } .legend li { display: flex; align-items: center; gap: 5px; } .acts { gap: 5px; }
.chg summary { cursor: pointer; font-weight: 540; } .chg ul { padding: 5px 0 0 14px; list-style: disc; } .chg li + li { margin-top: 2px; }
.cmp { overflow: hidden; } .cmp .head { padding: 9px 12px; border-bottom: 1px solid var(--line); } .cmp tbody th { border-bottom: 1px solid var(--line-2); font-weight: 520; } .cmp tbody tr:last-child th { border-bottom: 0; } .pname { color: var(--ink); font-size: 13px; } td.best { background: var(--good-soft); color: var(--good); font-weight: 600; }
.others summary { padding: 11px 14px; cursor: pointer; font-weight: 540; } .others li { padding: 9px 14px; border-top: 1px solid var(--line-2); }
@media (max-width: 760px) { .acts .btn { min-height: 36px; } }
</style>
