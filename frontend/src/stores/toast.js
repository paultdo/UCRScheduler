import { reactive } from 'vue'

export const toasts = reactive([])
let next = 1
export function dismiss(id) { const i = toasts.findIndex(t => t.id === id); if (i >= 0) toasts.splice(i, 1) }
export function toast(text, tone = 'info', action = null) {
  const id = next++
  toasts.push({ id, text, tone, action })
  if (toasts.length > 4) toasts.shift()
  setTimeout(() => dismiss(id), action ? 7000 : 4000)
}
