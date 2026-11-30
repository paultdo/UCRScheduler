<script setup>
import { STATUS } from '../utils/format'
defineProps({ status: String })
</script>
<template><span class="pill" :class="STATUS[status]?.tone ?? 'mute'">{{ STATUS[status]?.label ?? 'Unverified' }}</span></template>
