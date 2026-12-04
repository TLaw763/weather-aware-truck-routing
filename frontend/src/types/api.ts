// API contract with the Django backend (backend/routing/services/planner.py builds these).

export interface Health {
  status: string
}

export type RiskLevel = 'LOW' | 'MODERATE' | 'HIGH' | 'SEVERE' | 'NO_TRAVEL'
export type CheckpointInterval = 10 | 25 | 50
export type LngLat = [number, number]

export interface Place {
  label: string
  lng: number
  lat: number
}

export interface GeocodeResponse {
  results: Place[]
}

export interface PlanRequest {
  origin: Place
  destination: Place
  departure_at: string // ISO 8601 with offset
  load_lbs: number
  interval_mi: CheckpointInterval
  score_gusts?: boolean // default false: score sustained wind only
}

export interface Checkpoint {
  lng: number
  lat: number
  mile: number
  eta: string // ISO 8601, UTC
  wind_mph: number
  gust_mph: number
  rain_in_hr: number
  snow_in_hr: number
  level: RiskLevel
  driver: 'wind' | 'gusts' | 'rain' | 'snow' | 'load'
  wind_basis: 'sustained' | 'gusts'
}

export interface RouteSegment {
  level: RiskLevel
  coords: LngLat[]
}

export interface RouteOption {
  id: string
  name: string
  rank: number
  recommended: boolean
  provider: 'ors' | 'mapbox'
  truck_profile: boolean
  roads: string[]
  distance_mi: number
  duration_s: number
  arrival_at: string
  geometry: LngLat[]
  segments: RouteSegment[] // one per checkpoint, coloured by level
  checkpoints: Checkpoint[]
  miles_by_level: Record<RiskLevel, number>
  avg_risk: number
  max_level: RiskLevel
  blocked: boolean
}

export interface PlanResponse {
  departure_at: string
  load_lbs: number
  interval_mi: CheckpointInterval
  score_gusts: boolean
  origin: Place
  destination: Place
  risk_levels: RiskLevel[]
  routes: RouteOption[]
  recommended_id: string
  ranking: string[]
  reason: string
  warnings: string[]
}

export interface HeatmapRequest {
  routes: LngLat[][]
  start_at: string // ISO 8601; the grid starts at this hour (floored)
  load_lbs: number
  score_gusts?: boolean
}

/** Risk around the routes for each hour from start_at to start_at + hours. */
export interface HeatmapResponse {
  start_at: string // ISO 8601, UTC, on the hour
  hours: number // 48: arrays below have hours + 1 entries per point
  spacing_mi: number
  points: LngLat[]
  levels: number[][] // [point][hour]: 0 Low .. 4 No Travel, -1 outside the forecast
  wind_mph: number[][]
  gust_mph: number[][]
  rain_in_hr: number[][]
  snow_in_hr: number[][]
}
