<script setup>
import { computed } from 'vue'
import { usePlanner } from '../stores/planner'
import { plural, prettyCode, titleCase, unitText } from '../utils/format'
import Icon from './Icon.vue'
import StatusPill from './StatusPill.vue'
const planner = usePlanner()
const option = code => planner.selected?.options.find(o => o.code === code)
function pins(c) {
  const bits = []
  const label = list => list.map(crn => planner.sections[crn]?.section ?? crn).join(', ')
  if (c.enrolled.length) bits.push(`Enrolled in ${label(c.enrolled)}`)
  if (c.locked.length) bits.push(c.locked.length > 3 ? `Locked to ${c.locked.length} sections` : `Locked to ${label(c.locked)}`)
  if (c.banned.length) bits.push(`${c.banned.length} hidden`)
  if (c.reserved_ok) bits.push('Reserved seats OK')
  return bits.join(' · ')
}
const units = computed(() => planner.choices.filter(c => c.required).reduce((sum, c) => { const u = planner.courses[c.code]?.units ?? [0, 0]; return [sum[0] + u[0], sum[1] + u[1]] }, [0, 0]))
</script>

<template>
  <section aria-label="Courses">
    <ul class="list">
      <li v-for="c in planner.choices" :key="c.code" :class="{ optional: !c.required, hover: planner.hoverCode === c.code }" @mouseenter="planner.hoverCode = c.code" @mouseleave="planner.hoverCode = null">
        <button class="main" @click="planner.focusCode = c.code" :aria-label="`${prettyCode(c.code)}: view sections`">
          <span class="swatch" :style="{ background: `var(--c${c.color})` }" />
          <span class="grow txt"><span class="row"><strong>{{ prettyCode(c.code) }}</strong><span v-if="planner.loading.has(c.code)" class="spin" /><StatusPill v-else-if="option(c.code)" :status="option(c.code).status" /><span v-else-if="planner.courses[c.code]?.missing" class="pill bad">Not offered</span></span>
            <span class="ellipsis title">{{ titleCase(planner.courses[c.code]?.title) }}</span><span v-if="pins(c)" class="pins ellipsis"><Icon name="lock" :size="11" /> {{ pins(c) }}</span></span>
        </button>
        <span class="acts"><button class="tag" :aria-pressed="!c.required" :title="c.required ? 'Always included. Click to make optional.' : 'May be left out. Click to require.'" @click="planner.update(c.code, { required: !c.required })">{{ c.required ? 'Required' : 'Optional' }}</button>
          <button class="btn ghost icon sm" :aria-label="`Remove ${c.code}`" @click="planner.removeCourse(c.code)"><Icon name="x" :size="14" /></button></span>
      </li>
    </ul>
    <div v-if="planner.optional.length" class="row small pick"><label for="optional-count">Take</label><select id="optional-count" class="field sm" :value="planner.preferences.optional_count ?? ''" @change="planner.setPreferences({ optional_count: $event.target.value === '' ? null : +$event.target.value })"><option value="">all</option><option v-for="n in planner.optional.length" :key="n" :value="n - 1">{{ n - 1 }}</option></select><span>of {{ plural(planner.optional.length, 'optional course') }}</span></div>
    <p v-if="planner.choices.length" class="muted small total">{{ unitText(units) }} required</p>
  </section>
</template>

<style scoped>
.list { display: flex; flex-direction: column; gap: 6px; } li { display: flex; align-items: stretch; border: 1px solid var(--line); border-radius: 9px; background: var(--surface); transition: border-color .12s; } li.hover { border-color: var(--ink-3); } li.optional { border-style: dashed; }
.main { flex: 1; min-width: 0; display: flex; gap: 9px; align-items: flex-start; text-align: left; border: 0; background: none; padding: 9px 4px 9px 11px; cursor: pointer; } .main .swatch { margin-top: 5px; } .txt { display: flex; flex-direction: column; } .title { font-size: 12.500px; color: var(--ink-2); } .pins { font-size: 12px; color: var(--gold-text); display: flex; gap: 4px; align-items: center; } strong { font-weight: 620; white-space: nowrap; }
.acts { display: flex; flex-direction: column; align-items: flex-end; justify-content: space-between; padding: 5px 5px 7px; } .tag { order: 2; border: 0; background: none; font-size: 11.500px; color: var(--ink-3); cursor: pointer; padding: 0 4px; } .tag:hover { color: var(--ink); text-decoration: underline; }
.pick { margin-top: 8px; } .pick select { width: 62px; } .total { margin-top: 8px; }
</style>
