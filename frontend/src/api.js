export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status }
}

async function request(method, path, body, signal) {
  let response
  try {
    response = await fetch(`/api${path}`, {
      method, signal,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError('Cannot reach the scheduler server. Start it with npm run dev, then try again.', 0)
  }
  const data = await response.json().catch(() => null)
  if (response.ok && data) return data
  const detail = data?.detail
  const message = Array.isArray(detail) ? detail.map(d => d.msg?.replace(/^Value error, /, '')).join('. ') : detail
  // A dev proxy answers 5xx with no JSON when the Python server is down.
  throw new ApiError(message || 'The scheduler server had a problem with that request. Check its terminal output.', response.status)
}

const query = params => new URLSearchParams(Object.entries(params).filter(([, v]) => v != null && v !== '')).toString()

export const api = {
  terms: () => request('GET', '/terms'),
  search: (term, q, signal) => request('GET', `/search?${query({ term, q })}`, null, signal),
  options: term => request('GET', `/options?${query({ term })}`),
  courses: (body, signal) => request('POST', '/courses', body, signal),
  schedule: (body, signal) => request('POST', '/schedule', body, signal),
  explore: (body, signal) => request('POST', '/explore', body, signal),
  watches: term => request('GET', `/watches?${query({ term })}`),
  watch: (term, crns) => request('POST', '/watches', { term, crns }),
  unwatch: (term, crn) => request('DELETE', `/watches/${term}/${crn}`),
  events: (term, after = 0, limit = 50) => request('GET', `/events?${query({ term, after, limit })}`),
  live: () => request('GET', '/live'),
  settings: body => request('PUT', '/settings', body),
  history: (term, code) => request('GET', `/history?${query({ term, code })}`),
  past: (term, code) => request('GET', `/past?${query({ term, code })}`),
  section: (term, crn) => request('GET', `/section/${term}/${crn}`),
}
