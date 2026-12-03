import type { GeocodeResponse, Health, PlanRequest, PlanResponse } from '../types/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail ?? `Request failed (${res.status})`)
  }
  return res.json() as Promise<T>
}

export const getHealth = () => request<Health>('/health')

export const planTrip = (body: PlanRequest) =>
  request<PlanResponse>('/trips/plan', { method: 'POST', body: JSON.stringify(body) })

export const geocode = (q: string, signal?: AbortSignal) =>
  request<GeocodeResponse>(`/geocode?q=${encodeURIComponent(q)}`, { signal })
