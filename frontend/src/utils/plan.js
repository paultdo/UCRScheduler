import { DAY_LETTERS, person } from './format'

/** Timed weekday blocks for a list of sections. */
export const blocksOf = sections => sections.flatMap(s => s.meetings.flatMap(m =>
  m.start == null ? [] : m.days.map(day => ({ day, start: m.start, end: m.end, meeting: m, section: s }))))

const datesOverlap = (a, b) => !a.start_date || !b.start_date || !a.end_date || !b.end_date
  || (a.start_date <= b.end_date && b.start_date <= a.end_date)

export const overlaps = (a, b) => a.day === b.day && a.start < b.end && b.start < a.end && datesOverlap(a.meeting ?? {}, b.meeting ?? {})

/** Course codes in `others` that collide with `sections`. */
export function conflictsWith(sections, others) {
  const mine = blocksOf(sections), theirs = blocksOf(others)
  return [...new Set(theirs.filter(t => mine.some(m => overlaps(m, t))).map(t => t.section.code))]
}

export const bundleStatus = statuses => {
  for (const s of ['unknown', 'closed', 'waitlist_full', 'reserved_only', 'waitlist']) if (statuses.includes(s)) return s
  return 'open'
}

const pad = n => String(n).padStart(2, '0')
const stamp = (date, minutes) => `${date.replaceAll('-', '')}T${pad(Math.floor(minutes / 60))}${pad(minutes % 60)}00`
const escapeText = text => String(text).replace(/([\;,])/g, '\\$1').replace(/\n/g, '\\n')
const ICS_DAYS = ['MO', 'TU', 'WE', 'TH', 'FR', 'SA', 'SU']

function firstOn(start, days) {
  const date = new Date(`${start}T12:00Z`)
  for (let i = 0; i < 7; i++) {
    if (days.includes((date.getUTCDay() + 6) % 7)) return date.toISOString().slice(0, 10)
    date.setUTCDate(date.getUTCDate() + 1)
  }
}

/** UNTIL is in UTC: the last campus evening ends the next morning there. */
const dayAfter = date => { const d = new Date(`${date}T12:00Z`); d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10).replaceAll('-', '') }

/** Lines over 75 bytes must be folded for strict calendar apps. */
const fold = line => {
  const out = []
  let current = '', size = 0
  for (const ch of line) {
    const bytes = new TextEncoder().encode(ch).length
    if (size + bytes > 73) { out.push(current); current = ' '; size = 1 }
    current += ch; size += bytes
  }
  return [...out, current].join('\r\n')
}

export function toIcs(sections, finals, name) {
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//UCR Scheduler//EN', 'CALSCALE:GREGORIAN', `X-WR-CALNAME:${escapeText(name)}`,
    'BEGIN:VTIMEZONE', 'TZID:America/Los_Angeles',
    'BEGIN:DAYLIGHT', 'TZOFFSETFROM:-0800', 'TZOFFSETTO:-0700', 'TZNAME:PDT', 'DTSTART:19700308T020000', 'RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU', 'END:DAYLIGHT',
    'BEGIN:STANDARD', 'TZOFFSETFROM:-0700', 'TZOFFSETTO:-0800', 'TZNAME:PST', 'DTSTART:19701101T020000', 'RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU', 'END:STANDARD', 'END:VTIMEZONE']
  const now = new Date().toISOString().replace(/[-:]|\.\d+/g, '')
  const add = (uid, title, date, start, end, extra) => lines.push('BEGIN:VEVENT', `UID:${uid}@ucr-scheduler`, `DTSTAMP:${now}`,
    `DTSTART;TZID=America/Los_Angeles:${stamp(date, start)}`, `DTEND;TZID=America/Los_Angeles:${stamp(date, end)}`, `SUMMARY:${escapeText(title)}`, ...extra, 'END:VEVENT')
  for (const s of sections) s.meetings.forEach((m, i) => {
    if (m.start == null || !m.days.length || !m.start_date || !m.end_date) return
    const place = m.building === 'ONLINE' ? 'Online' : [m.building_name ?? m.building, m.room].filter(Boolean).join(' ')
    add(`${s.crn}-${i}-${m.start_date}`, `${s.code} ${s.type}`, firstOn(m.start_date, m.days), m.start, m.end, [
      `RRULE:FREQ=WEEKLY;BYDAY=${m.days.map(d => ICS_DAYS[d]).join(',')};UNTIL=${dayAfter(m.end_date)}T075959Z`,
      ...(place ? [`LOCATION:${escapeText(place)}`] : []), `DESCRIPTION:${escapeText(`CRN ${s.crn}\n${s.instructors.map(person).join(', ')}`)}`])
  })
  for (const f of finals) add(`final-${f.code}-${f.date}`, `${f.code} final exam (confirm)`, f.date, f.start, f.end, ['DESCRIPTION:From the registrar finals matrix. Confirm with Final Exam Live Search.'])
  return [...lines, 'END:VCALENDAR'].map(fold).join('\r\n') + '\r\n'
}

export function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const planText = (sections, label) => [label, ...sections.map(s =>
  `${s.code} ${s.type} ${s.section}  CRN ${s.crn}  ${s.meetings.map(m => m.start == null ? 'arranged' : `${m.days.map(d => DAY_LETTERS[d]).join('')} ${pad(Math.floor(m.start / 60))}:${pad(m.start % 60)}–${pad(Math.floor(m.end / 60))}:${pad(m.end % 60)}`).join(', ')}`)].join('\n')

export const encodeShare = data => btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(data)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
export const decodeShare = text => JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(text.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0))))
