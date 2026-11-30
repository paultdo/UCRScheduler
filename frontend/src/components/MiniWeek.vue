<script setup>
import { computed } from 'vue'
import { blocksOf } from '../utils/plan'
const props = defineProps({ sections: Array, colorOf: Function, height: { type: Number, default: 62 } })
const blocks = computed(() => blocksOf(props.sections))
const days = computed(() => blocks.value.some(b => b.day > 4) ? 7 : 5)
const lo = 8 * 60, hi = 21 * 60
</script>
<template>
  <svg :viewBox="`0 0 ${days * 20} 60`" preserveAspectRatio="none" :style="{ height: `${height}px` }" aria-hidden="true">
    <line v-for="d in days - 1" :key="d" :x1="d * 20" :x2="d * 20" y1="0" y2="60" stroke="var(--line-2)" stroke-width=".6" />
    <rect v-for="(b, i) in blocks" :key="i" :x="b.day * 20 + 1.500" width="17" rx="1.500" :y="Math.max(0, (b.start - lo) / (hi - lo) * 60)" :height="Math.max(2, (b.end - b.start) / (hi - lo) * 60)" :fill="`var(--c${colorOf(b.section.code)})`" />
  </svg>
</template>
<style scoped>svg { display: block; width: 100%; }</style>
