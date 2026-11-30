<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api'
import CoursePast from '../components/CoursePast.vue'
import Icon from '../components/Icon.vue'
import RatingChip from '../components/RatingChip.vue'
import SeatBar from '../components/SeatBar.vue'
import Sparkline from '../components/Sparkline.vue'
import StatusPill from '../components/StatusPill.vue'
import { ago, meetingText, placeText, plural, prettyCode, titleCase } from '../utils/format'
import { useLive } from '../stores/live'
import { usePlanner } from '../stores/planner'
import { toast } from '../stores/toast'

const planner = usePlanner(), live = useLive()
const filter = ref('all')
const FILTERS = [['all', 'All'], ['mine', 'In my schedule'], ['watching', 'Watching'], ['open', 'Open only']]
const tick = ref(0)
const timer = setInterval(() => { tick.value++ }, 5000)
onBeforeUnmount(() => clearInterval(timer))
const since = at => (tick.value, at ? ago(at) : '')

const chosen = computed(() => new Set(planner.selected?.crns ?? []))
const groups = computed(() => {
  const byCode = new Map()
  for (const code of planner.codes) byCode.set(code, new Map((planner.courses[code]?.sections ?? []).map(s => [s.crn, planner.sections[s.crn] ?? s])))
  for (const s of live.watchedSections) {
    if (!byCode.has(s.code)) byCode.set(s.code, new Map())
    if (!byCode.get(s.code).has(s.crn)) byCode.get(s.code).set(s.crn, planner.sections[s.crn] ?? s)
  }
  return [...byCode].map(([code, map]) => {
    const all = [...map.values()]
    const shown = all.filter(s => filter.value === 'mine' ? chosen.value.has(s.crn)
      : filter.value === 'watching' ? live.watches.has(s.crn)
      : filter.value === 'open' ? planner.statusOf(s) === 'open' : true)
    return { code, all, shown, planned: planner.codes.includes(code), title: planner.courses[code]?.title ?? all[0]?.title, open: all.filter(s => planner.statusOf(s) === 'open').length }
  })
})
const visible = computed(() => groups.value.filter(g => g.shown.length))
const emptyText = computed(() => ({
  mine: ['No schedule selected', 'Pick a schedule in Build and its sections appear here.'],
  watching: ['Nothing watched yet', 'Press the bell on any section to hear when a seat or waitlist spot opens.'],
  open: ['No open sections', 'Every section in your plan is full or reserved right now. Watch one to hear when that changes.'],
  all: ['No courses yet', 'Add courses in Build to follow their seats here.'],
})[filter.value])

const series = reactive({})
const requested = new Set()
async function loadHistory(code) {
  const key = `${planner.term}-${code}`
  if (requested.has(key)) return
  requested.add(key)
  try { Object.assign(series, (await api.history(planner.term, code)).series) } catch { requested.delete(key) }
}
watch(() => groups.value.map(g => g.code).join(), () => groups.value.forEach(g => loadHistory(g.code)), { immediate: true })
watch(() => planner.refreshedAt, () => { requested.clear(); groups.value.forEach(g => loadHistory(g.code)) })
const openPast = reactive(new Set())
const togglePast = code => openPast.has(code) ? openPast.delete(code) : openPast.add(code)

async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast(`Copied ${text}`, 'good') } catch { toast(`Copy was blocked. The CRN is ${text}.`, 'bad') }
}
const waitText = s => s.waiting == null ? 'Unknown' : s.wait_capacity ? `${s.waiting} waiting / ${plural(s.wait_capacity, 'spot')}` : s.waiting ? `${s.waiting} waiting` : 'No waitlist'
const KINDS = {
  opened: ['check', 'good'], waitlist_opened: ['plus', 'good'], reserved_opened: ['plus', 'warn'], waitlist_moved: ['down', 'info'], almost_full: ['bell', 'warn'],
  filled: ['x', 'bad'], waitlist_full: ['x', 'bad'], cancelled: ['ban', 'bad'], instructor: ['user', 'info'], meeting: ['calendar', 'info'],
}
const onlyWatched = ref(false)
const feed = computed(() => live.events.filter(e => !onlyWatched.value || e.watched).slice(0, 40))
const INTERVALS = [[30, '30 seconds'], [60, '1 minute'], [120, '2 minutes'], [300, '5 minutes']]
const permissionText = computed(() => ({ granted: 'On for this browser', denied: 'Blocked in browser settings', default: 'Not turned on', unsupported: 'Not supported here' })[live.permission])
onMounted(() => { live.markSeen(); live.refreshStatus() })
watch(() => live.events[0]?.id, () => live.markSeen())
</script>

<template>
  <div class="view"><div class="view-inner">
    <div class="row spread wrap">
      <div class="row wrap"><h2>Live seats</h2>
        <span class="small muted" aria-live="off">{{ planner.refreshing ? 'Updating' : planner.refreshedAt ? `Updated ${since(planner.refreshedAt)}` : 'Not updated yet' }}</span>
        <button class="btn sm" :disabled="planner.refreshing || !planner.codes.length" @click="planner.refresh(true)"><span v-if="planner.refreshing" class="spin" /><Icon v-else name="refresh" :size="14" />Refresh now</button>
      </div>
      <div class="seg" role="group" aria-label="Show sections"><button v-for="[key, label] in FILTERS" :key="key" :aria-pressed="filter === key" @click="filter = key">{{ label }}</button></div>
    </div>
    <p v-if="planner.liveError" class="note warn">{{ planner.liveError }}</p>

    <div class="cols">
      <div class="stack main">
        <div v-if="!visible.length" class="panel empty"><h2>{{ emptyText[0] }}</h2><p>{{ emptyText[1] }}</p></div>
        <section v-for="g in visible" :key="g.code" class="panel group" :aria-label="prettyCode(g.code)">
          <header class="ghead">
            <span class="swatch" :style="{ background: g.planned ? `var(--c${planner.color(g.code)})` : 'var(--ink-3)' }" />
            <button class="name" @click="planner.focusCode = g.code" :disabled="!g.planned"><strong>{{ prettyCode(g.code) }}</strong> <span class="muted">{{ titleCase(g.title) }}</span></button>
            <span class="small muted nw">{{ g.open }} of {{ g.all.length }} open</span>
            <button class="btn ghost sm" :aria-expanded="openPast.has(g.code)" @click="togglePast(g.code)">Past terms<Icon name="down" :size="13" :style="{ transform: openPast.has(g.code) ? 'rotate(180deg)' : '' }" /></button>
          </header>
          <div class="table-wrap"><table>
            <thead><tr><th scope="col">Section</th><th scope="col">Meets</th><th scope="col">Instructor</th><th scope="col">Seats</th><th scope="col">Waitlist</th><th scope="col">Status</th><th scope="col">History</th><th scope="col"><span class="sr">Actions</span></th></tr></thead>
            <tbody>
              <tr v-for="s in g.shown" :key="s.crn" :class="{ mine: chosen.has(s.crn) }">
                <td class="c-sec"><div class="nw">{{ s.type }} {{ s.section }}</div><button class="crn mono" :title="`Copy CRN ${s.crn}`" :aria-label="`Copy CRN ${s.crn}`" @click="copy(s.crn)">{{ s.crn }}<Icon name="copy" :size="11" /></button></td>
                <td class="c-meet"><div v-for="(m, i) in s.meetings" :key="i" class="nw">{{ meetingText(m) }} <span class="muted small">{{ placeText(m) }}</span></div></td>
                <td class="c-prof"><RatingChip :section="s" /></td>
                <td class="c-seat"><SeatBar :section="s" /></td>
                <td class="c-wait small nw" :class="{ muted: !s.waiting }">{{ waitText(s) }}</td>
                <td class="c-stat"><StatusPill :status="planner.statusOf(s)" /></td>
                <td class="c-hist"><Sparkline :points="series[s.crn]" /></td>
                <td class="c-act"><div class="acts">
                  <button class="btn icon sm" :class="{ on: live.watches.has(s.crn) }" :aria-pressed="live.watches.has(s.crn)" :aria-label="`Watch ${g.code} ${s.type} ${s.section}`" :title="live.watches.has(s.crn) ? 'Stop watching' : 'Tell me when this opens'" @click="live.toggle(s.crn)"><Icon name="bell" :size="14" /></button>
                  <template v-if="g.planned">
                    <button class="btn icon sm" :class="{ on: planner.choice(g.code)?.locked.includes(s.crn) }" :aria-pressed="planner.choice(g.code)?.locked.includes(s.crn)" :aria-label="`Lock ${g.code} ${s.type} ${s.section}`" title="Only build schedules with this section" @click="planner.toggleIn(g.code, 'locked', s.crn)"><Icon name="lock" :size="14" /></button>
                    <button class="btn sm" :class="{ on: planner.choice(g.code)?.enrolled.includes(s.crn) }" :aria-pressed="planner.choice(g.code)?.enrolled.includes(s.crn)" title="I already have a seat in this section" @click="planner.toggleIn(g.code, 'enrolled', s.crn)">Enrolled</button>
                  </template>
                </div></td>
              </tr>
            </tbody>
          </table></div>
          <CoursePast v-if="openPast.has(g.code)" :term="planner.term" :code="g.code" />
        </section>
      </div>

      <aside class="stack side">
        <section class="panel card" aria-labelledby="alerts-h">
          <h2 id="alerts-h">Alerts</h2>
          <p class="small muted">{{ live.watches.size ? `Watching ${plural(live.watches.size, 'section')}.` : 'Press a bell to watch a section.' }} Alerts need the scheduler server running on this computer.</p>
          <div class="row spread"><div><div class="label">Browser notifications</div><div class="small muted">{{ permissionText }}</div></div><button v-if="live.permission === 'default'" class="btn sm primary" @click="live.askPermission()">Turn on</button></div>
          <label class="check" for="alert-sound"><input id="alert-sound" type="checkbox" v-model="live.sound">Play a sound when a seat opens</label>
          <label class="check" for="alert-auto"><input id="alert-auto" type="checkbox" v-model="live.auto">Refresh seats while this page is open</label>
          <label v-if="live.status?.desktop_supported" class="check" for="alert-desktop"><input id="alert-desktop" type="checkbox" :checked="live.status.desktop_notifications" @change="live.saveSettings({ desktop_notifications: $event.target.checked })">Notify on this Mac when the tab is closed</label>
          <div class="row spread"><label class="label" for="alert-interval">Check watched sections every</label>
            <select id="alert-interval" class="field sm pick" :value="live.status?.interval" :disabled="!live.status" @change="live.saveSettings({ interval: Number($event.target.value) })">
              <option v-for="[v, t] in INTERVALS" :key="v" :value="v">{{ t }}</option><option v-if="live.status && !INTERVALS.some(i => i[0] === live.status.interval)" :value="live.status.interval">{{ live.status.interval }} seconds</option></select></div>
          <p v-if="!live.status" class="note bad">The scheduler server isn't answering, so alerts are paused.</p>
          <p v-else-if="live.status.error" class="note warn">Last check failed: {{ live.status.error }}</p>
          <p v-else-if="live.status.last_poll" class="small muted">Last checked {{ since(live.status.last_poll) }}</p>
        </section>
        <section class="panel card" aria-labelledby="feed-h">
          <div class="row spread"><h2 id="feed-h">Activity</h2><label class="check small" for="feed-watched"><input id="feed-watched" type="checkbox" v-model="onlyWatched">Watched only</label></div>
          <p v-if="!feed.length" class="small muted">Seat changes show up here as UCR reports them.</p>
          <ol class="feed scroll" tabindex="0" aria-label="Seat changes"><li v-for="e in feed" :key="e.id">
            <span class="dot" :class="KINDS[e.kind]?.[1] ?? 'info'"><Icon :name="KINDS[e.kind]?.[0] ?? 'bell'" :size="12" /></span>
            <div class="grow"><div class="small"><strong>{{ e.label }}</strong></div><div class="small">{{ e.detail }}</div></div><span class="small muted nw">{{ since(e.at) }}</span>
          </li></ol>
        </section>
      </aside>
    </div>
  </div></div>
</template>

<style scoped>
.view-inner { max-width: 1480px; } .nw { white-space: nowrap; }
.cols { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 14px; align-items: start; } .main { gap: 12px; min-width: 0; } .side { gap: 12px; min-width: 0; }
.group { overflow: hidden; } .ghead { display: flex; align-items: center; gap: 9px; padding: 8px 12px; border-bottom: 1px solid var(--line); flex-wrap: wrap; }
.name { flex: 1; min-width: 0; border: 0; background: none; padding: 2px 0; text-align: left; cursor: pointer; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .name:disabled { cursor: default; } .name:not(:disabled):hover strong { text-decoration: underline; }
td { padding-block: 6px; } tr.mine td { background: var(--gold-soft); } .c-seat { min-width: 150px; } .c-prof { max-width: 190px; }
.crn { display: inline-flex; align-items: center; gap: 4px; padding: 0; border: 0; background: none; color: var(--ink-3); font-size: 12px; cursor: pointer; } .crn:hover { color: var(--blue-text); }
.acts { display: flex; gap: 4px; justify-content: flex-end; }
.card { padding: 13px 14px; display: flex; flex-direction: column; gap: 10px; } .pick { width: auto; }
.feed { display: flex; flex-direction: column; max-height: 380px; margin: 0 -4px; padding: 0 4px; } .feed li { display: flex; gap: 9px; padding: 8px 0; border-top: 1px solid var(--line-2); } .feed li:first-child { border-top: 0; }
.dot { width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; flex: none; } .dot.good { background: var(--good-soft); color: var(--good); } .dot.warn { background: var(--warn-soft); color: var(--warn); } .dot.bad { background: var(--bad-soft); color: var(--bad); } .dot.info { background: var(--mute-soft); color: var(--mute); }
@media (max-width: 1100px) { .cols { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 760px) {
  .group thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); } .group .table-wrap > table, .group .table-wrap tbody { display: block; }
  .group .table-wrap tr { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 5px 10px; padding: 10px 12px; border-bottom: 1px solid var(--line-2); } .group .table-wrap td { display: block; padding: 0; border: 0; min-width: 0; max-width: none; } tr.mine { background: var(--gold-soft); } tr.mine td { background: none; }
  .c-sec { grid-area: 1 / 1; } .c-stat { grid-area: 1 / 2; } .c-meet, .c-prof, .c-seat { grid-column: 1 / -1; } .c-wait { grid-area: 5 / 1; } .c-hist { grid-area: 5 / 2; } .c-act { grid-column: 1 / -1; } .acts { justify-content: flex-start; } .acts .btn { min-height: 36px; } .acts .btn.icon { width: 40px; } .seg { width: 100%; overflow-x: auto; }
}
</style>
