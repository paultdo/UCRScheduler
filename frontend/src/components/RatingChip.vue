<script setup>
import { computed } from 'vue'
import { person } from '../utils/format'
const props = defineProps({ section: Object, detail: Boolean })
const r = computed(() => props.section.rating)
const tone = computed(() => r.value?.score == null ? 'mute' : r.value.score >= 4 ? 'good' : r.value.score >= 3 ? 'warn' : 'bad')
const names = computed(() => props.section.instructors.length ? props.section.instructors.map(person) : ['Instructor TBA'])
const missing = { not_found: 'no RMP match', ambiguous: 'several RMP matches', unrated: 'no reviews', unavailable: 'RMP offline', deferred: 'rating loading' }
</script>
<template>
  <span class="rate"><span class="ellipsis" :title="names.join(', ')">{{ names[0] }}<template v-if="names.length > 1"> +{{ names.length - 1 }}</template></span>
    <a v-if="r?.score != null" class="pill plain" :class="tone" :href="r.url || r.search_url" target="_blank" rel="noopener noreferrer" @click.stop :title="r.source === 'manual' ? 'Your rating' : 'Rate My Professors'">{{ r.score.toFixed(1) }}<template v-if="r.source === 'manual'"> (yours)</template></a>
    <span v-if="detail && r?.score != null && r.source !== 'manual'" class="muted small">{{ r.num_ratings }} reviews<template v-if="r.difficulty != null">, difficulty {{ r.difficulty.toFixed(1) }}</template><template v-if="r.would_take_again != null">, {{ Math.round(r.would_take_again) }}% again</template></span>
    <a v-else-if="detail && r?.search_url" class="small muted" :href="r.search_url" target="_blank" rel="noopener noreferrer">{{ missing[r.status] ?? 'RMP' }}</a></span>
</template>
<style scoped>.rate { display: inline-flex; align-items: center; gap: 6px; min-width: 0; max-width: 100%; flex-wrap: wrap; } a.pill { text-decoration: none; } a.pill:hover { text-decoration: underline; }</style>
