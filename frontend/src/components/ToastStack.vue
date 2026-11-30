<script setup>
import { dismiss, toasts } from '../stores/toast'
</script>
<template>
  <div class="toasts no-print" role="status" aria-live="polite">
    <TransitionGroup name="t"><div v-for="t in toasts" :key="t.id" class="toast" :class="t.tone"><span>{{ t.text }}</span><button v-if="t.action" @click="t.action.run(); dismiss(t.id)">{{ t.action.label }}</button></div></TransitionGroup>
  </div>
</template>
<style scoped>
.toasts { position: fixed; left: 50%; bottom: 20px; transform: translateX(-50%); display: flex; flex-direction: column; gap: 8px; align-items: center; z-index: 60; pointer-events: none; width: max-content; max-width: calc(100vw - 32px); }
.toast { pointer-events: auto; display: flex; gap: 14px; align-items: center; padding: 9px 14px; border-radius: 9px; background: var(--ink); color: var(--bg); font-size: 13.500px; box-shadow: var(--shadow); } .toast::before { content: ''; width: 8px; height: 8px; border-radius: 50%; background: var(--ink-3); flex: none; } .toast.good::before { background: #3dc27c; } .toast.bad::before { background: #f0625a; }
button { border: 0; background: none; color: inherit; font-weight: 650; cursor: pointer; text-decoration: underline; text-underline-offset: 3px; padding: 0; }
.t-enter-active, .t-leave-active { transition: all .2s; } .t-enter-from, .t-leave-to { opacity: 0; transform: translateY(8px); }
</style>
