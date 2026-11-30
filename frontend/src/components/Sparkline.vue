<script setup>
import { computed } from 'vue'
import { ago, plural } from '../utils/format'
/** points: [[at, enrollment, capacity, open, waiting], ...] oldest first; draws open seats as a step line. */
const props = defineProps({ points: { type: Array, default: () => [] } })
const W = 72, H = 22, P = 3
const pts = computed(() => props.points.filter(p => p[3] != null))
const shape = computed(() => {
  const list = pts.value
  if (!list.length) return null
  const now = Date.now() / 1000, t0 = list[0][0], span = Math.max(now - t0, 1)
  const max = Math.max(...list.map(p => p[3]), 1)
  const x = t => P + (t - t0) / span * (W - 2 * P), y = v => H - P - Math.max(0, v) / max * (H - 2 * P)
  let d = `M${x(t0).toFixed(1)} ${y(list[0][3]).toFixed(1)}`
  for (const p of list.slice(1)) d += `H${x(p[0]).toFixed(1)}V${y(p[3]).toFixed(1)}`
  d += `H${W - P}`
  return { line: d, area: `${d}V${H - P}H${P}Z`, cy: y(list.at(-1)[3]) }
})
const tone = computed(() => {
  const list = pts.value, delta = list.length > 1 ? list.at(-1)[3] - list[0][3] : 0
  return delta < 0 ? 'bad' : delta > 0 ? 'good' : 'flat'
})
const label = computed(() => {
  const list = pts.value
  if (list.length < 2) return 'No seat changes recorded yet'
  return `${plural(list[0][3], 'open seat')} ${ago(list[0][0])}, ${list.at(-1)[3]} now`
})
</script>
<template>
  <svg v-if="shape" class="spark" :class="tone" :viewBox="`0 0 ${W} ${H}`" :width="W" :height="H" role="img" :aria-label="label"><title>{{ label }}</title>
    <line :x1="P" :x2="W - P" :y1="H - P" :y2="H - P" stroke="var(--line)" stroke-width="1" />
    <path :d="shape.area" fill="currentColor" opacity=".13" /><path :d="shape.line" fill="none" stroke="currentColor" stroke-width="1.500" stroke-linejoin="round" /><circle :cx="W - P" :cy="shape.cy" r="2.200" fill="currentColor" />
  </svg>
  <span v-else class="muted small">—</span>
</template>
<style scoped>.spark { display: block; overflow: visible; } .spark.flat { color: var(--ink-3); } .spark.bad { color: var(--bad); } .spark.good { color: var(--good); }</style>
