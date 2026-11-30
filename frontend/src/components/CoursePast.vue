<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../api'
import { person, plural } from '../utils/format'
const props = defineProps({ term: String, code: String })
const past = ref(null), error = ref(null)
async function load() {
  past.value = null; error.value = null
  try { past.value = (await api.past(props.term, props.code)).past } catch (e) { error.value = e.message }
}
watch(() => [props.term, props.code], load, { immediate: true })
const filled = computed(() => (past.value ?? []).filter(p => p.enrolled >= p.capacity || p.waiting > 0).length)
</script>
<template>
  <div class="past">
    <p v-if="error" class="note bad">{{ error }} <button class="btn sm" @click="load">Try again</button></p>
    <p v-else-if="!past" class="row muted small"><span class="spin" /> Checking earlier terms at UCR</p>
    <p v-else-if="!past.length" class="muted small">{{ code }} was not offered in the earlier terms we checked.</p>
    <template v-else>
      <p class="small"><strong>Filled {{ filled }} of {{ plural(past.length, 'past term') }}.</strong> <span class="muted">Counts are final numbers for lecture sections.</span></p>
      <div class="table-wrap"><table>
        <thead><tr><th scope="col">Term</th><th scope="col">Enrolled</th><th scope="col">Waiting</th><th scope="col">Instructors</th></tr></thead>
        <tbody><tr v-for="p in past" :key="p.term"><td class="nw">{{ p.label }}</td><td class="nw"><span :class="{ bad: p.enrolled >= p.capacity }">{{ p.enrolled }} / {{ p.capacity }}</span></td><td>{{ p.waiting || '0' }}</td><td>{{ p.instructors.map(person).join(', ') || 'Not listed' }}</td></tr></tbody>
      </table></div>
    </template>
  </div>
</template>
<style scoped>.past { display: flex; flex-direction: column; gap: 6px; padding: 10px 14px; background: var(--sunken); border-top: 1px solid var(--line-2); } .nw { white-space: nowrap; } .past .row { display: flex; }</style>
