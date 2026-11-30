export const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
export const DAY_SHORT = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
export const DAY_LETTERS = ['M', 'T', 'W', 'R', 'F', 'S', 'U']

export const clock = m => {
  if (m == null) return ''
  const hour = Math.floor(m / 60) % 24, minute = m % 60
  return `${hour % 12 || 12}${minute ? `:${String(minute).padStart(2, '0')}` : ''}${hour < 12 ? 'a' : 'p'}`
}
export const clockLong = m => {
  const hour = Math.floor(m / 60) % 24
  return `${hour % 12 || 12}:${String(Math.round(m % 60)).padStart(2, '0')} ${hour < 12 ? 'AM' : 'PM'}`
}
export const range = (start, end) => {
  const a = clock(start), b = clock(end)
  return a.at(-1) === b.at(-1) ? `${a.slice(0, -1)}–${b}` : `${a}–${b}`
}
export const dayLetters = days => days.map(d => DAY_LETTERS[d]).join('')
export const meetingText = m => m.start == null ? 'Time arranged' : `${dayLetters(m.days)} ${range(m.start, m.end)}`
export const placeText = m => !m.building ? (m.start == null ? '' : 'Room TBA') : m.building === 'ONLINE' ? 'Online' : `${m.building} ${m.room ?? ''}`.trim()
export const duration = minutes => {
  const h = Math.floor(minutes / 60), m = Math.round(minutes % 60)
  return h ? `${h}h${m ? ` ${m}m` : ''}` : `${m}m`
}
export const plural = (n, noun) => `${n} ${noun}${n === 1 ? '' : 's'}`
export const unitText = ([lo, hi]) => lo == null ? 'Units vary' : lo === hi ? plural(lo, 'unit') : `${lo}–${hi} units`
export const prettyCode = code => code.replace(/^([A-Z&]+)/, '$1 ')
/** "Rusich, Ryan" → "Ryan Rusich" */
export const person = name => !name ? 'Instructor TBA' : name.includes(',') ? name.split(',').reverse().map(s => s.trim()).join(' ') : name
const SMALL = new Set(['and', 'of', 'in', 'the', 'to', 'for', 'a', 'an', 'with', 'on'])
const CAPS = /^(I{1,3}|IV|VI{0,3}|IX|RCRS:?|UC|UCR|US|U\.S\.|AI|VLSI|DNA|RNA|3D|2D)$/
export const titleCase = text => (text ?? '').split(/\s+/).map((w, i) => {
  if (CAPS.test(w)) return w
  const lower = w.toLowerCase()
  return i && SMALL.has(lower) ? lower : lower.replace(/(^|[-/(&])([a-z])/g, (_, p, c) => p + c.toUpperCase())
}).join(' ')
export const ago = seconds => {
  const s = Math.max(0, Date.now() / 1000 - seconds)
  if (s < 10) return 'just now'
  if (s < 90) return `${Math.round(s)}s ago`
  if (s < 5400) return `${Math.round(s / 60)}m ago`
  if (s < 129600) return `${Math.round(s / 3600)}h ago`
  return `${Math.round(s / 86400)}d ago`
}
export const dateText = iso => new Date(`${iso}T12:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })

export const STATUS = {
  open: { label: 'Open', tone: 'good' },
  waitlist: { label: 'Waitlist', tone: 'warn' },
  reserved_only: { label: 'Reserved only', tone: 'warn' },
  reserved: { label: 'Reserved only', tone: 'warn' },
  waitlist_full: { label: 'Waitlist full', tone: 'bad' },
  full: { label: 'Full', tone: 'bad' },
  closed: { label: 'Full', tone: 'bad' },
  unknown: { label: 'Unverified', tone: 'mute' },
  enrolled: { label: 'Enrolled', tone: 'info' },
}
export const metricNames = {
  late_start: 'Later starts', early_end: 'Earlier finishes', few_gaps: 'Fewer gaps', few_days: 'Fewer days',
  professors: 'Better professors', seats: 'Safer seats', finals: 'Spread-out finals',
}
export const PRESETS = {
  balanced: { label: 'Balanced', weights: { late_start: 1, early_end: 1, few_gaps: 1, few_days: 1, professors: 1, seats: 1, finals: 0.5 } },
  sleep: { label: 'Sleep in', weights: { late_start: 3, early_end: 0, few_gaps: 0.5, few_days: 0.5, professors: 0.5, seats: 0.5, finals: 0 } },
  early: { label: 'Done early', weights: { late_start: 0, early_end: 3, few_gaps: 1, few_days: 0.5, professors: 0.5, seats: 0.5, finals: 0 } },
  days: { label: 'Fewest days', weights: { late_start: 0.5, early_end: 0.5, few_gaps: 0.5, few_days: 3, professors: 0.5, seats: 0.5, finals: 0 } },
  profs: { label: 'Best profs', weights: { late_start: 0.5, early_end: 0.5, few_gaps: 0.5, few_days: 0.5, professors: 3, seats: 0.5, finals: 0 } },
  seats: { label: 'Safest seats', weights: { late_start: 0.5, early_end: 0.5, few_gaps: 0.5, few_days: 0.5, professors: 0.5, seats: 3, finals: 0 } },
}
