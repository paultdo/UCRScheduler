import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { api } from '../api'
import { PRESETS } from '../utils/format'
import { decodeShare, encodeShare } from '../utils/plan'
import { toast } from './toast'

const KEY = 'ucr-scheduler-v2'
export const COLORS = 8
export const defaultPreferences = () => ({
  seats: 'open', earliest: null, latest: null, days_off: [], blocks: [], min_break: 0, lunch: false,
  delivery: 'any', avoid_final_conflicts: true, optional_count: null, min_units: null, max_units: null,
})
const newChoice = (code, color) => ({ code, color, required: true, reserved_ok: false, locked: [], enrolled: [], banned: [] })
const load = () => { try { return JSON.parse(localStorage.getItem(KEY)) ?? {} } catch { return {} } }
const shareHash = () => { try { return location.hash.startsWith('#plan=') ? decodeShare(location.hash.slice(6)) : null } catch { return null } }

export const usePlanner = defineStore('planner', () => {
  const stored = load()
  const terms = ref([])
  const term = ref(stored.term ?? null)
  const lists = ref(stored.lists ?? {})            // term → course choices
  const preferences = ref({ ...defaultPreferences(), ...stored.preferences })
  const weights = ref({ ...PRESETS.balanced.weights, ...stored.weights })
  const useRmp = ref(stored.useRmp ?? true)
  const ratings = ref(stored.ratings ?? {})
  const saved = ref(stored.saved ?? [])
  const sections = ref({})                         // crn → section, current term only
  const courses = ref({})                          // code → course with bundles
  const result = ref(null)
  const selectedId = ref(null)
  const solving = ref(false)
  const loading = ref(new Set())
  const error = ref(null)
  const warnings = ref([])
  const refreshedAt = ref(null)
  const refreshing = ref(false)
  const liveError = ref(null)
  const focusCode = ref(null)                      // course drawer
  const hoverCode = ref(null)

  const choices = computed(() => lists.value[term.value] ?? [])
  const codes = computed(() => choices.value.map(c => c.code))
  const choice = code => choices.value.find(c => c.code === code)
  const color = code => choice(code)?.color ?? 0
  const schedules = computed(() => result.value?.schedules ?? [])
  const selectedIndex = computed(() => Math.max(0, schedules.value.findIndex(s => s.id === selectedId.value)))
  const selected = computed(() => schedules.value[selectedIndex.value] ?? null)
  const sectionsOf = schedule => (schedule?.crns ?? []).map(crn => sections.value[crn]).filter(Boolean)
  const selectedSections = computed(() => sectionsOf(selected.value))
  const optional = computed(() => choices.value.filter(c => !c.required))
  const termInfo = computed(() => terms.value.find(t => t.code === term.value))
  const statusOf = section => {
    const c = choice(section.code)
    if (c?.enrolled.includes(section.crn)) return 'enrolled'
    return c?.reserved_ok ? section.status_reserved : section.status
  }
  const seatsOf = section => choice(section.code)?.reserved_ok ? section.usable_reserved : section.usable
  const activeFilters = computed(() => {
    const p = preferences.value, d = defaultPreferences()
    return Object.keys(d).filter(k => k !== 'optional_count' && JSON.stringify(p[k]) !== JSON.stringify(d[k])).length
  })

  watch([term, lists, preferences, weights, useRmp, ratings, saved], () => {
    try {
      localStorage.setItem(KEY, JSON.stringify({ term: term.value, lists: lists.value, preferences: preferences.value, weights: weights.value, useRmp: useRmp.value, ratings: ratings.value, saved: saved.value }))
    } catch { /* Storage may be disabled; the session still works. */ }
  }, { deep: true })

  const mergeSections = list => { for (const s of list) sections.value[s.crn] = s }
  const mergeCourses = list => { for (const c of list) { courses.value[c.code] = c; mergeSections(c.sections) } }

  async function start() {
    try {
      const data = await api.terms()
      terms.value = data.terms
      const shared = shareHash()
      if (shared) importShare(shared)
      if (!data.terms.some(t => t.code === term.value)) term.value = data.default
      error.value = null
      await loadCourses()
    } catch (e) { error.value = e.message }
  }

  async function setTerm(code) {
    if (code === term.value) return
    term.value = code
    sections.value = {}; courses.value = {}; result.value = null; selectedId.value = null; focusCode.value = null
    await loadCourses()
  }

  async function loadCourses(list = codes.value) {
    if (!list.length) { result.value = null; return }
    const forTerm = term.value
    for (const c of list) loading.value.add(c)
    try {
      const data = await api.courses({ term: forTerm, codes: list, use_rmp: useRmp.value })
      if (forTerm !== term.value) return
      mergeCourses(data.courses)
      warnings.value = data.warnings
      refreshedAt.value = Date.now() / 1000
      for (const c of data.courses.filter(c => c.missing)) toast(`${c.code} isn't offered in ${termInfo.value?.label ?? 'this term'}.`, 'bad')
      error.value = null
      solveSoon(0)
    } catch (e) { error.value = e.message } finally { for (const c of list) loading.value.delete(c) }
  }

  async function addCourse(code, { quiet = false } = {}) {
    if (codes.value.includes(code)) { focusCode.value = code; return }
    if (choices.value.length >= 12) { toast('You can plan up to 12 courses at a time. Remove one first.', 'bad'); return }
    const used = choices.value.map(c => c.color)
    const next = [...Array(COLORS).keys()].find(i => !used.includes(i)) ?? choices.value.length % COLORS
    lists.value = { ...lists.value, [term.value]: [...choices.value, newChoice(code, next)] }
    if (!quiet) await loadCourses([code])
  }
  function removeCourse(code) {
    const list = choices.value, index = list.findIndex(c => c.code === code)
    if (index < 0) return
    const removed = list[index], forTerm = term.value
    lists.value = { ...lists.value, [forTerm]: list.filter(c => c.code !== code) }
    if (focusCode.value === code) focusCode.value = null
    toast(`Removed ${code}`, 'info', { label: 'Undo', run: () => {
      const now = [...(lists.value[forTerm] ?? [])]
      if (now.some(c => c.code === code)) return
      now.splice(index, 0, removed)
      lists.value = { ...lists.value, [forTerm]: now }
      if (term.value === forTerm) solveSoon(0)
    } })
    codes.value.length ? solveSoon() : (result.value = null)
  }
  function update(code, patch) {
    lists.value = { ...lists.value, [term.value]: choices.value.map(c => c.code === code ? { ...c, ...patch } : c) }
    solveSoon()
  }
  const toggleIn = (code, key, crn) => {
    const c = choice(code), has = c[key].includes(crn)
    const patch = { [key]: has ? c[key].filter(x => x !== crn) : [...c[key], crn] }
    if (!has) for (const other of ['locked', 'enrolled', 'banned']) if (other !== key) patch[other] = c[other].filter(x => x !== crn)
    update(code, patch)
  }
  const lockBundle = (code, crns) => update(code, { locked: crns, banned: choice(code).banned.filter(c => !crns.includes(c)) })
  const clearPins = code => update(code, { locked: [], enrolled: [], banned: [] })

  let timer, controller, showBest = false
  /** Edits that change what "best" means jump to the new top schedule; live updates keep your place. */
  function solveBest() { showBest = true; solveSoon() }
  function solveSoon(delay = 250) { clearTimeout(timer); timer = setTimeout(solve, delay) }
  async function solve() {
    controller?.abort()
    const usable = choices.value.filter(c => !courses.value[c.code]?.missing)
    if (!usable.length) { result.value = null; solving.value = false; return }
    const mine = controller = new AbortController()
    solving.value = true
    try {
      const data = await api.schedule({
        term: term.value, use_rmp: useRmp.value, professor_ratings: ratings.value, weights: weights.value,
        preferences: preferences.value, limit: 60,
        courses: usable.map(({ code, required, reserved_ok, locked, enrolled, banned }) => ({ code, required, reserved_ok, locked, enrolled, banned })),
      }, mine.signal)
      if (mine.signal.aborted) return
      mergeSections(Object.values(data.sections))
      result.value = data
      warnings.value = data.warnings
      if (showBest || !data.schedules.some(s => s.id === selectedId.value)) selectedId.value = data.schedules[0]?.id ?? null
      showBest = false
      error.value = null
    } catch (e) { if (e.name !== 'AbortError') error.value = e.message } finally { if (controller === mine) solving.value = false }
  }

  /** Pull fresh seat counts; re-rank only when something that matters changed. */
  async function refresh(force = false) {
    if (!codes.value.length || refreshing.value || !term.value) return
    const forTerm = term.value, fingerprint = () => codes.value.flatMap(c => (courses.value[c]?.sections ?? []).map(s => `${s.crn}${s.status}${s.usable}${s.waiting}`)).join()
    const before = fingerprint()
    refreshing.value = true
    try {
      const data = await api.courses({ term: forTerm, codes: codes.value, refresh: true, use_rmp: useRmp.value })
      if (forTerm !== term.value) return
      mergeCourses(data.courses)
      refreshedAt.value = Date.now() / 1000
      liveError.value = data.warnings[0] ?? null
      if (before !== fingerprint()) solveSoon(0)
      else if (force) toast('Seat counts are current. Nothing changed.', 'good')
    } catch (e) { liveError.value = e.message; if (force) toast(e.message, 'bad') } finally { refreshing.value = false }
  }

  const select = id => { selectedId.value = id }
  const step = delta => { const s = schedules.value[selectedIndex.value + delta]; if (s) selectedId.value = s.id }

  function setPreferences(patch) { preferences.value = { ...preferences.value, ...patch }; solveBest() }
  function setWeights(patch) { weights.value = { ...weights.value, ...patch }; solveBest() }
  function setRating(name, value) {
    const score = Number(value), next = { ...ratings.value }
    if (value === '' || !(score >= 1 && score <= 5)) delete next[name]; else next[name] = score
    ratings.value = next; solveSoon()
  }
  function applyFix(patch) {
    if (patch.preferences) preferences.value = { ...preferences.value, ...patch.preferences }
    if (patch.unlock) update(patch.unlock, { locked: [], banned: [] })
    if (patch.optional) update(patch.optional, { required: false })
    if (patch.remove) return removeCourse(patch.remove)
    solveSoon(0)
  }

  function savePlan(schedule = selected.value, name) {
    if (!schedule) return
    const existing = saved.value.find(p => p.term === term.value && p.id === schedule.id)
    if (existing) { toast(`Already saved as ${existing.name}`); return }
    const mine = saved.value.filter(p => p.term === term.value)
    const letter = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'].find(l => !mine.some(p => p.name === `Plan ${l}`)) ?? `${mine.length + 1}`
    const list = sectionsOf(schedule)
    saved.value = [...saved.value, { id: schedule.id, name: name ?? `Plan ${letter}`, term: term.value, crns: schedule.crns, at: Date.now() / 1000,
      score: schedule.score, facts: schedule.facts, finals: schedule.finals, colors: Object.fromEntries(choices.value.map(c => [c.code, c.color])), sections: JSON.parse(JSON.stringify(list)) }]
    toast(`Saved as ${name ?? `Plan ${letter}`}`, 'good')
  }
  const isSaved = schedule => !!schedule && saved.value.some(p => p.term === term.value && p.id === schedule.id)
  const removePlan = plan => {
    const index = saved.value.indexOf(plan)
    saved.value = saved.value.filter(p => p !== plan)
    toast(`Deleted ${plan.name}`, 'info', { label: 'Undo', run: () => { const l = [...saved.value]; l.splice(index, 0, plan); saved.value = l } })
  }
  const renamePlan = (plan, name) => { saved.value = saved.value.map(p => p === plan ? { ...p, name: name.trim() || p.name } : p) }

  const shareUrl = (schedule = selected.value) => `${location.origin}/#plan=${encodeShare({ v: 1, t: term.value, c: choices.value.map(({ code, required }) => [code, required ? 1 : 0]), s: schedule?.crns ?? [] })}`
  function importShare(data) {
    history.replaceState(null, '', location.pathname)
    if (data?.v !== 1 || !/^\d{6}$/.test(data.t) || !Array.isArray(data.c)) return
    const valid = data.c.filter(([c]) => /^[A-Z&]{2,6}\d{2,3}[A-Z]{0,3}$/.test(c)).slice(0, 12)
    term.value = data.t
    lists.value = { ...lists.value, [data.t]: valid.map(([code, required], i) => ({ ...newChoice(code, i % COLORS), required: !!required })) }
    selectedId.value = [...(data.s ?? [])].sort().join('-') || null
    toast('Opened a shared plan', 'good')
  }

  return { terms, term, termInfo, choices, codes, choice, color, optional, preferences, weights, useRmp, ratings, saved, sections, courses, result, schedules,
    selected, selectedId, selectedIndex, selectedSections, sectionsOf, statusOf, seatsOf, solving, loading, error, warnings, refreshedAt, refreshing, liveError,
    focusCode, hoverCode, activeFilters, start, setTerm, loadCourses, addCourse, removeCourse, update, toggleIn, lockBundle, clearPins, solve, solveSoon, refresh,
    select, step, setPreferences, setWeights, setRating, applyFix, savePlan, isSaved, removePlan, renamePlan, shareUrl, mergeCourses, mergeSections }
})
