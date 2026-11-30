<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../api'
import { usePlanner } from '../stores/planner'
import { plural, prettyCode, titleCase } from '../utils/format'
import Icon from './Icon.vue'
const planner = usePlanner()
const q = ref(''), results = ref([]), open = ref(false), active = ref(0), busy = ref(false), failed = ref(null), catalog = ref('ready')
let timer, controller
const isCode = computed(() => /^[a-z&]{2,6}[\s\-_]*\d{1,3}[a-z]{0,3}$/i.test(q.value.trim()))
watch(q, () => { clearTimeout(timer); controller?.abort(); failed.value = null; if (!q.value.trim()) { results.value = []; open.value = false; busy.value = false; return } busy.value = true; open.value = true; timer = setTimeout(run, 180) })
async function run() {
  const mine = controller = new AbortController()
  try {
    const data = await api.search(planner.term, q.value.trim(), mine.signal)
    results.value = data.results; catalog.value = data.catalog; active.value = 0
  } catch (e) { if (e.name === 'AbortError') return; failed.value = e.message; results.value = [] }
  if (controller === mine) busy.value = false
}
function pick(code) { q.value = ''; open.value = false; planner.addCourse(code) }
function submit() {
  const hit = results.value[active.value]
  if (hit && !busy.value) return pick(hit.code)
  if (isCode.value) {
    const [, s, n, x] = q.value.trim().toUpperCase().match(/^([A-Z&]+)[\s\-_]*(\d+)([A-Z]*)$/)
    pick(`${s}${n.padStart(x.length >= 2 ? 2 : 3, '0')}${x}`)
  }
}
const move = d => { if (results.value.length) active.value = (active.value + d + results.value.length) % results.value.length }
</script>

<template>
  <div class="search" @focusout="e => { if (!e.currentTarget.contains(e.relatedTarget)) open = false }">
    <label class="sr" for="course-search">Add a course by code or title</label>
    <Icon name="search" class="mag" /><input id="course-search" class="field" v-model="q" placeholder="Add a course by code or title" autocomplete="off" role="combobox" aria-controls="course-results" :aria-expanded="open" :aria-activedescendant="open && results.length ? `hit-${active}` : undefined" :disabled="!planner.term" @focus="open = !!q" @keydown.down.prevent="move(1)" @keydown.up.prevent="move(-1)" @keydown.enter.prevent="submit" @keydown.esc="open = false" />
    <kbd v-if="!q">/</kbd><span v-else-if="busy" class="spin" />
    <ul v-if="open" id="course-results" role="listbox" class="scroll">
      <li v-for="(r, i) in results" :key="r.code" :id="`hit-${i}`" role="option" :aria-selected="i === active" @mousedown.prevent="pick(r.code)" @mousemove="active = i">
        <strong>{{ prettyCode(r.code) }}</strong><span class="ellipsis grow">{{ titleCase(r.title) }}</span>
        <span v-if="planner.codes.includes(r.code)" class="muted small">Added</span><span v-else class="small nowrap" :class="r.seats > 0 ? 'good' : r.seats === 0 ? 'bad' : 'muted'">{{ r.seats == null ? '' : r.seats > 0 ? plural(r.seats, 'seat') : 'Full' }}</span>
      </li>
      <li v-if="failed" class="msg bad">{{ failed }}</li>
      <li v-else-if="!busy && !results.length" class="msg">No {{ planner.termInfo?.label }} course matches “{{ q }}”.<template v-if="catalog === 'loading'"> Course titles are still loading; codes work now.</template></li>
    </ul>
  </div>
</template>

<style scoped>
.search { position: relative; } .mag { position: absolute; left: 10px; top: 10px; color: var(--ink-3); pointer-events: none; } .field { padding-left: 32px; padding-right: 32px; min-height: 36px; } kbd { position: absolute; right: 9px; top: 8px; font: 12px var(--mono); color: var(--ink-3); border: 1px solid var(--line); border-radius: 4px; padding: 0 6px; } .spin { position: absolute; right: 11px; top: 11px; }
ul { position: absolute; z-index: 30; left: 0; right: 0; top: calc(100% + 4px); background: var(--raised); border: 1px solid var(--line); border-radius: 9px; box-shadow: var(--shadow); max-height: 340px; padding: 4px; } li { display: flex; gap: 8px; align-items: baseline; padding: 7px 9px; border-radius: 6px; cursor: pointer; font-size: 13px; } li strong { white-space: nowrap; font-weight: 600; } li[aria-selected='true'] { background: var(--blue-soft); } .msg { cursor: default; color: var(--ink-2); } .nowrap { white-space: nowrap; }
</style>
