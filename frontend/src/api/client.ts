import type {
  GeocodeResponse,
  Health,
  HeatmapRequest,
  HeatmapResponse,
  PlanRequest,
  PlanResponse,
} from '../types/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...init,
    })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    throw new Error("Can't reach the server. Check your connection and try again.")
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(errorMessage(body, res.status))
  }
  return res.json() as Promise<T>
}

export const getHealth = () => request<Health>('/health')

export const planTrip = (body: PlanRequest) =>
  request<PlanResponse>('/trips/plan', { method: 'POST', body: JSON.stringify(body) })

export const fetchHeatmap = (body: HeatmapRequest, signal?: AbortSignal) =>
  request<HeatmapResponse>('/trips/heatmap', { method: 'POST', body: JSON.stringify(body), signal })

export const geocode = (q: string, signal?: AbortSignal) =>
  request<GeocodeResponse>(`/geocode?q=${encodeURIComponent(q)}`, { signal })

/** DRF sends {detail} for errors we raise and {field: [messages]} for validation errors. */
function errorMessage(body: unknown, status: number): string {
  if (body && typeof body === 'object') {
    const b = body as Record<string, unknown>
    if (typeof b.detail === 'string') return b.detail
    const first = Object.entries(b)[0]
    if (first) {
      const [field, msgs] = first
      const msg = Array.isArray(msgs) ? msgs.join(' ') : JSON.stringify(msgs)
      return field === 'non_field_errors' ? msg : `${field}: ${msg}`
    }
  }
  if (status === 502 || status === 503 || status === 504)
    return 'The server is unavailable or starting up. Try again in a moment.'
  return `Request failed (${status})`
}
