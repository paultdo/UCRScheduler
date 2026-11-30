import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { api } from '../api'
import { usePlanner } from './planner'
import { toast } from './toast'

const KEY = 'ucr-scheduler-live'
const URGENT = new Set(['opened', 'waitlist_opened', 'reserved_opened'])

export const useLive = defineStore('live', () => {
  const planner = usePlanner()
  let prefs = {}
  try { prefs = JSON.parse(localStorage.getItem(KEY)) ?? {} } catch { /* use defaults */ }
  const auto = ref(prefs.auto ?? true)
  const sound = ref(prefs.sound ?? true)
  const seen = ref(prefs.seen ?? {})          // term → last event id the user has looked at
  const watches = ref(new Set())
  const watchedSections = ref([])
  const events = ref([])
  const status = ref(null)
  const permission = ref(typeof Notification === 'undefined' ? 'unsupported' : Notification.permission)
  const unread = computed(() => events.value.filter(e => e.watched && e.id > (seen.value[planner.term] ?? 0)).length)
  let latest = null, eventTerm = null

  watch([auto, sound, seen], () => { try { localStorage.setItem(KEY, JSON.stringify({ auto: auto.value, sound: sound.value, seen: seen.value })) } catch { /* ignore */ } }, { deep: true })
  watch(unread, n => { document.title = n ? `(${n}) UCR Scheduler` : 'UCR Scheduler' })

  const setWatches = data => {
    watches.value = new Set(data.watches); watchedSections.value = data.sections
    planner.mergeSections(data.sections)
  }
  async function loadWatches() { if (planner.term) try { setWatches(await api.watches(planner.term)) } catch { /* shown by status */ } }
  async function toggle(crns) {
    const list = [].concat(crns), all = list.every(c => watches.value.has(c))
    try {
      if (all) for (const crn of list) setWatches(await api.unwatch(planner.term, crn))
      else {
        setWatches(await api.watch(planner.term, list))
        askPermission()
      }
      toast(all ? `Stopped watching ${list.length === 1 ? `CRN ${list[0]}` : `${list.length} sections`}` : `Watching ${list.length === 1 ? `CRN ${list[0]}` : `${list.length} sections`} for openings`, all ? 'info' : 'good')
      refreshStatus()
    } catch (e) { toast(e.message, 'bad') }
  }
  async function askPermission() {
    if (permission.value === 'default') permission.value = await Notification.requestPermission()
  }
  function chime() {
    if (!sound.value) return
    try {
      const ctx = new AudioContext()
      ;[660, 880].forEach((f, i) => {
        const osc = ctx.createOscillator(), gain = ctx.createGain(), t = ctx.currentTime + i * 0.16
        osc.frequency.value = f; osc.connect(gain).connect(ctx.destination)
        gain.gain.setValueAtTime(0.0001, t); gain.gain.exponentialRampToValueAtTime(0.18, t + 0.02); gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.4)
        osc.start(t); osc.stop(t + 0.42)
      })
      setTimeout(() => ctx.close(), 1200)
    } catch { /* audio blocked until interaction */ }
  }
  async function pollEvents() {
    const term = planner.term
    if (!term) return
    if (eventTerm !== term) { latest = null; eventTerm = term; events.value = [] }
    try {
      const first = latest === null
      const data = await api.events(term, first ? 0 : latest)
      if (term !== planner.term) return
      latest = data.latest_id
      if (first) { events.value = data.events; return }
      if (!data.events.length) return
      events.value = [...data.events, ...events.value].slice(0, 200)
      const mine = data.events.filter(e => e.watched)
      for (const e of mine.slice(0, 3)) {
        const good = URGENT.has(e.kind)
        toast(`${e.label}: ${e.detail}`, good ? 'good' : 'info')
        if (permission.value === 'granted' && (good || e.kind === 'waitlist_moved')) new Notification(`${e.label}`, { body: `${e.detail} · CRN ${e.crn}`, tag: `${e.crn}-${e.kind}` })
      }
      if (mine.some(e => URGENT.has(e.kind))) chime()
      if (mine.length) loadWatches()
    } catch { /* the header shows connection problems */ }
  }
  const markSeen = () => { if (events.value[0]) seen.value = { ...seen.value, [planner.term]: events.value[0].id } }
  async function refreshStatus() { try { status.value = await api.live() } catch { status.value = null } }
  async function saveSettings(patch) { try { status.value = await api.settings(patch) } catch (e) { toast(e.message, 'bad') } }

  function start() {
    refreshStatus(); pollEvents()
    setInterval(pollEvents, 20_000)
    setInterval(refreshStatus, 30_000)
    setInterval(() => { if (auto.value && document.visibilityState === 'visible') planner.refresh() }, 45_000)
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible' && auto.value && Date.now() / 1000 - (planner.refreshedAt ?? 0) > 45) planner.refresh()
    })
    watch(() => planner.term, () => { loadWatches(); pollEvents() }, { immediate: true })
  }
  return { auto, sound, watches, watchedSections, events, status, permission, unread, toggle, askPermission, markSeen, saveSettings, start, refreshStatus, loadWatches }
})
