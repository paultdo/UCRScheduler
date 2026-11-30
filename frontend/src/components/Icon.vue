<script setup>
defineProps({ name: String, size: { type: Number, default: 16 } })
const paths = {
  search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14Zm5 12 4 4', x: 'M6 6l12 12M18 6 6 18', plus: 'M12 5v14M5 12h14', lock: 'M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3', check: 'M5 12.5 10 17 19 7',
  bell: 'M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15L6 16ZM10 20.5h4', left: 'M14.5 6 8.5 12l6 6', right: 'M9.5 6l6 6-6 6', down: 'M6 9.5l6 6 6-6', refresh: 'M19 12a7 7 0 1 1-2.2-5.1M19 4v4h-4', star: 'm12 4 2.4 5.2 5.6.7-4.1 3.9 1.1 5.6-5-2.8-5 2.8 1.1-5.6L4 9.900l5.600-.7L12 4Z',
  copy: 'M9 9h10v11H9zM5 15V4h10', link: 'M10 14a4 4 0 0 0 5.700 0l3-3a4 4 0 0 0-5.700-5.700l-1 1M14 10a4 4 0 0 0-5.700 0l-3 3A4 4 0 0 0 11 18.700l1-1', calendar: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4', print: 'M7 9V4h10v5M7 17H4V9h16v8h-3M7 14h10v6H7z', sun: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.500 1.500M17.500 17.500 19 19M19 5l-1.500 1.500M6.500 17.500 5 19', moon: 'M19 14.500A7.500 7.500 0 0 1 9.500 5a7.500 7.500 0 1 0 9.500 9.500Z', sliders: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 4.500v5M9 14.500v5', ban: 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16ZM6.500 6.500l11 11', out: 'M14 5h5v5M19 5l-8 8M17 14v5H5V7h5', user: 'M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM5 20c.8-3.500 3.500-5.500 7-5.500s6.200 2 7 5.500',
}
</script>
<template><svg :width="size" :height="size" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="paths[name]" /></svg></template>
