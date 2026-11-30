<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api'
import Icon from '../components/Icon.vue'
import RatingChip from '../components/RatingChip.vue'
import SeatBar from '../components/SeatBar.vue'
import StatusPill from '../components/StatusPill.vue'
import { meetingText, placeText, plural, prettyCode, titleCase, unitText } from '../utils/format'
import { defaultPreferences, usePlanner } from '../stores/planner'

const planner = usePlanner()
const KEY = 'ucr-scheduler-explore'
let stored = {}
try { stored = JSON.parse(localStorage.getItem(KEY)) ?? {} } catch { /* defaults */ }
const filters = reactive({ query: '', subject: '', attribute: '', level: 'any', openOnly: true, fits: true, ...stored })
const options = ref({ subjects: [], attributes: [] }), optionsError = ref(null)
const results = ref(null), truncated = ref(false), loading = ref(false), error = ref(null)
const expanded = reactive(new Set()), adding = reactive(new Set())
const LEVELS = [['any', 'Any level'], ['lower', 'Lower div'], ['upper', 'Upper div'], ['graduate', 'Graduate']]
// UCR's own prefixes. Only unambiguous college names are spelled out.
const COLLEGES = { BU: 'Business (BU)', EN: 'Engineering (EN)', ED: 'Education (ED)', PP: 'Public Policy (PP)', NA: 'Natural sciences college (NA)', HS: 'Humanities and social sciences college (HS)', U: 'University-wide (U)' }

const attributeGroups = computed(() => {
  const groups = new Map()
  for (const a of options.value.attributes) {
    const match = a.description.match(/^([A-Z]{1,2})-\s*(.+)$/)
    const name = match ? COLLEGES[match[1]] ?? match[1] : 'Other'
    if (!groups.has(name)) groups.set(name, [])
    groups.get(name).push({ code: a.code, label: match?.[2] ?? a.description })
  }
  return [...groups].sort(([a], [b]) => (a === 'Other') - (b === 'Other') || a.localeCompare(b))
})
const ready = computed(() => filters.query.trim().length >= 2 || filters.subject || filters.attribute)
const keep = computed(() => filters.fits ? planner.selected?.crns ?? [] : [])

let timer, controller
function searchSoon(delay = 350) {
  clearTimeout(timer); controller?.abort()
  if (!ready.value) { results.value = null; error.value = null; loading.value = false; return }
  loading.value = true
  timer = setTimeout(search, delay)
}
async function search() {
  const mine = controller = new AbortController()
  loading.value = true
  try {
    const data = await api.explore({
      term: planner.term, query: filters.query.trim(), subject: filters.subject || null, attribute: filters.attribute || null, level: filters.level,
      open_only: filters.openOnly, keep: keep.value, preferences: filters.fits ? planner.preferences : { ...defaultPreferences(), seats: 'any' },
    }, mine.signal)
    if (mine.signal.aborted) return
    results.value = data.courses; truncated.value = data.truncated; error.value = null; expanded.clear()
  } catch (e) { if (e.name !== 'AbortError') { error.value = e.message; results.value = null } } finally { if (controller === mine) loading.value = false }
}
watch(filters, () => { try { localStorage.setItem(KEY, JSON.stringify(filters)) } catch { /* ignore */ } ; searchSoon() }, { deep: true })
watch(() => keep.value.join(), () => searchSoon())
watch(() => JSON.stringify(planner.preferences), () => { if (filters.fits) searchSoon() })
async function loadOptions() {
  if (!planner.term) return
  optionsError.value = null
  try { options.value = await api.options(planner.term) } catch (e) { optionsError.value = e.message }
}
watch(() => planner.term, () => { loadOptions(); results.value = null; searchSoon(0) })
onMounted(() => { loadOptions(); searchSoon(0) })
onBeforeUnmount(() => { clearTimeout(timer); controller?.abort() })

const byCrn = c => Object.fromEntries(c.sections.map(s => [s.crn, s]))
const bestSections = c => { const map = byCrn(c); return (c.best ?? []).map(crn => map[crn]).filter(Boolean) }
const lead = c => bestSections(c)[0] ?? c.sections[0]
const planned = code => planner.codes.includes(code)
async function add(c) {
  adding.add(c.code)
  try { planner.mergeCourses([{ ...c, missing: false, updated_at: c.sections[0]?.updated_at ?? null }]); await planner.addCourse(c.code) } finally { adding.delete(c.code) }
}
const toggle = code => expanded.has(code) ? expanded.delete(code) : expanded.add(code)
const clear = () => Object.assign(filters, { query: '', subject: '', attribute: '', level: 'any' })
const hidden = computed(() => filters.fits && results.value ? results.value.filter(c => !c.fits).length : 0)
</script>

<template>
  <div class="view"><div class="view-inner">
    <h2>Find a class that fits</h2>
    <form class="panel filters" @submit.prevent="searchSoon(0)">
      <div class="fgrid">
        <div class="f"><label class="label" for="ex-q">Title or code</label><input id="ex-q" class="field" type="search" v-model="filters.query" placeholder="jazz, statistics, CS 1" autocomplete="off" maxlength="80"></div>
        <div class="f"><label class="label" for="ex-sub">Subject</label><select id="ex-sub" class="field" v-model="filters.subject"><option value="">Any subject</option><option v-for="s in options.subjects" :key="s.code" :value="s.code">{{ s.code }}: {{ s.description }}</option></select></div>
        <div class="f"><label class="label" for="ex-attr">Breadth requirement</label><select id="ex-attr" class="field" v-model="filters.attribute"><option value="">Any requirement</option><optgroup v-for="[name, list] in attributeGroups" :key="name" :label="name"><option v-for="a in list" :key="a.code" :value="a.code">{{ a.label }}</option></optgroup></select></div>
      </div>
      <div class="row wrap spread">
        <div class="seg" role="group" aria-label="Course level"><button v-for="[k, t] in LEVELS" :key="k" type="button" :aria-pressed="filters.level === k" @click="filters.level = k">{{ t }}</button></div>
        <div class="row wrap checks"><label class="check" for="ex-open"><input id="ex-open" type="checkbox" v-model="filters.openOnly">Open seats only</label>
          <label class="check" for="ex-fit"><input id="ex-fit" type="checkbox" v-model="filters.fits"><span>Fits my current schedule<span v-if="filters.fits && !planner.selected" class="muted"> (none picked, using your rules only)</span></span></label></div>
      </div>
      <p v-if="optionsError" class="note warn">Couldn't load subjects and requirements. {{ optionsError }} <button type="button" class="btn sm" @click="loadOptions">Try again</button></p>
    </form>

    <div v-if="error" class="note bad row spread wrap"><span>{{ error }}</span><button class="btn sm" @click="searchSoon(0)">Try again</button></div>
    <div v-else-if="!ready" class="panel empty"><h2>Choose at least one filter</h2><p>Type two or more letters of a title, pick a subject, or pick a breadth requirement. Level and seat options narrow those results.</p></div>
    <template v-else>
      <div class="row spread wrap small muted" aria-live="polite">
        <span class="row"><span v-if="loading" class="spin" />{{ loading ? 'Searching UCR' : results ? `${plural(results.length, 'course')}${hidden ? `, ${hidden} with conflicts listed last` : ''}` : '' }}</span>
        <button v-if="ready" class="btn ghost sm" @click="clear">Clear filters</button></div>
      <p v-if="truncated && !loading" class="note info">There were more matches than UCR returns at once. Add a subject or level to see the rest.</p>
      <div v-if="results && !results.length && !loading" class="panel empty"><h2>No matching courses</h2><p>{{ filters.openOnly ? 'Try turning off “Open seats only”, or use a broader title.' : 'Try a broader title or a different requirement.' }}</p></div>
      <ul v-if="results?.length" class="panel list" :class="{ dim: loading }">
        <li v-for="c in results" :key="c.code">
          <div class="item">
            <div class="grow info">
              <div class="row wrap t"><strong class="nw">{{ prettyCode(c.code) }}</strong><span>{{ titleCase(c.title) }}</span><span class="muted small nw">{{ unitText(c.units) }}</span></div>
              <div class="row wrap small meta"><StatusPill :status="c.status" /><span>{{ plural(c.seats ?? 0, 'open seat') }}</span>
                <span v-if="c.fits" class="good">{{ filters.fits ? 'Fits' : 'Allows' }} {{ c.fits }} of {{ plural(c.total, 'option') }}</span><span v-else class="bad">{{ filters.fits ? 'Conflicts with your schedule or rules' : 'No available options' }}</span></div>
              <div v-if="bestSections(c).length" class="small best"><span v-for="s in bestSections(c)" :key="s.crn"><span class="muted">{{ s.type }}</span> {{ s.meetings.map(meetingText).join(', ') || 'Time arranged' }}</span></div>
              <RatingChip v-if="lead(c)" :section="lead(c)" class="small" />
            </div>
            <div class="row acts"><button class="btn sm ghost" :aria-expanded="expanded.has(c.code)" :aria-label="`Sections of ${c.code}`" @click="toggle(c.code)">{{ plural(c.sections.length, 'section') }}<Icon name="down" :size="13" :style="{ transform: expanded.has(c.code) ? 'rotate(180deg)' : '' }" /></button>
              <button v-if="planned(c.code)" class="btn sm on" @click="planner.focusCode = c.code"><Icon name="check" :size="14" />Added</button>
              <button v-else class="btn sm primary" :disabled="adding.has(c.code)" :aria-label="`Add ${c.code}`" @click="add(c)"><span v-if="adding.has(c.code)" class="spin" /><Icon v-else name="plus" :size="14" />Add</button></div>
          </div>
          <div v-if="expanded.has(c.code)" class="table-wrap secs"><table><thead><tr><th scope="col">Section</th><th scope="col">CRN</th><th scope="col">Meets</th><th scope="col">Instructor</th><th scope="col">Seats</th><th scope="col">Status</th></tr></thead>
            <tbody><tr v-for="s in c.sections" :key="s.crn" :class="{ pick: c.best?.includes(s.crn) }"><td class="nw">{{ s.type }} {{ s.section }}</td><td class="mono">{{ s.crn }}</td><td><div v-for="(m, i) in s.meetings" :key="i" class="nw">{{ meetingText(m) }} <span class="muted">{{ placeText(m) }}</span></div></td><td><RatingChip :section="s" /></td><td class="seatcell"><SeatBar :section="s" compact /></td><td><StatusPill :status="planner.statusOf(s)" /></td></tr></tbody></table></div>
        </li>
      </ul>
      <div v-else-if="loading" class="panel list" aria-hidden="true"><div v-for="i in 5" :key="i" class="skel"><i /><i /></div></div>
    </template>
  </div></div>
</template>

<style scoped>
.filters { padding: 14px; display: flex; flex-direction: column; gap: 12px; } .fgrid { display: grid; grid-template-columns: 1.200fr 1fr 1.200fr; gap: 12px; } .f { display: flex; flex-direction: column; gap: 4px; min-width: 0; } .checks { gap: 8px 18px; }
.nw { white-space: nowrap; } .list { overflow: hidden; transition: opacity .15s; } .list.dim { opacity: .55; } .list > li + li { border-top: 1px solid var(--line-2); }
.item { display: flex; gap: 14px; padding: 11px 14px; align-items: flex-start; } .info { display: flex; flex-direction: column; gap: 5px; } .t { gap: 2px 9px; } .meta { gap: 4px 10px; } .best { display: flex; flex-wrap: wrap; gap: 2px 14px; } .acts { flex: none; }
.secs { background: var(--sunken); border-top: 1px solid var(--line-2); } .seatcell { min-width: 140px; } tr.pick td { background: var(--gold-soft); }
.skel { padding: 14px; display: flex; flex-direction: column; gap: 9px; border-top: 1px solid var(--line-2); } .skel:first-child { border-top: 0; } .skel i { height: 11px; width: 42%; border-radius: 4px; background: var(--line-2); } .skel i + i { width: 26%; }
@media (max-width: 760px) { .fgrid { grid-template-columns: 1fr; } .item { flex-direction: column; } .acts { align-self: stretch; justify-content: space-between; } .acts .btn { min-height: 36px; } .filters .seg { width: 100%; overflow-x: auto; } }
</style>
