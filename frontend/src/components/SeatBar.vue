<script setup>
import { computed } from 'vue'
import { plural } from '../utils/format'
import { usePlanner } from '../stores/planner'
const props = defineProps({ section: Object, compact: Boolean })
const planner = usePlanner()
const seats = computed(() => planner.seatsOf(props.section))
const pct = n => `${Math.max(0, Math.min(100, n / Math.max(props.section.capacity, 1) * 100))}%`
const text = computed(() => {
  const s = props.section, parts = []
  if (seats.value == null) parts.push('Seats unknown')
  else if (seats.value > 0) parts.push(`${seats.value} of ${s.capacity} open`)
  else if (s.reserved_open > 0) parts.push(`0 open, ${s.reserved_open} reserved`)
  else parts.push(`${s.enrolled}/${s.capacity} full`)
  if (s.waiting > 0) parts.push(`${s.waiting} waiting`)
  return parts.join(' · ')
})
const trend = computed(() => {
  const t = props.section.trend
  return t?.delta ? `${t.delta > 0 ? '+' : '−'}${plural(Math.abs(t.delta), 'seat')} in ${t.hours < 1 ? 'the last hour' : t.hours < 48 ? `${Math.round(t.hours)}h` : `${Math.round(t.hours / 24)}d`}` : null
})
</script>
<template>
  <div class="seat" :title="trend ?? undefined">
    <div class="track" aria-hidden="true"><i :style="{ width: pct(section.enrolled) }" :class="(seats ?? 0) > 5 ? 'ok' : (seats ?? 0) > 0 ? 'low' : 'none'" /><i class="res" v-if="section.reserved_open > 0" :style="{ width: pct(section.reserved_open) }" /></div>
    <span class="txt">{{ text }}<span v-if="trend && !compact" class="trend" :class="section.trend.delta < 0 ? 'bad' : 'good'"> {{ trend }}</span></span>
  </div>
</template>
<style scoped>
.seat { display: flex; flex-direction: column; gap: 3px; min-width: 0; } .track { display: flex; height: 5px; border-radius: 3px; background: var(--line-2); overflow: hidden; } .track i { display: block; height: 100%; } .ok { background: var(--good); } .low { background: var(--gold); } .none { background: var(--bad); } .res { background: repeating-linear-gradient(135deg, var(--ink-3) 0 2px, transparent 2px 5px); } .txt { font-size: 12px; color: var(--ink-2); } .trend { white-space: nowrap; }
</style>
