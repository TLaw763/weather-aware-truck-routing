// API contract with the Django backend. Shapes beyond Health are drafts until milestone 3.

export interface Health {
  status: string
}

export type RiskLevel = 'LOW' | 'MODERATE' | 'HIGH' | 'SEVERE' | 'NO_TRAVEL'
export type CheckpointInterval = 10 | 25 | 50

export interface PlanRequest {
  origin: string
  destination: string
  departure_at: string // ISO 8601
  load_lbs: number
  interval_mi: CheckpointInterval
  score_gusts?: boolean // default false: score sustained wind only
}

export interface Checkpoint {
  lng: number
  lat: number
  mile: number
  eta: string
  wind_mph: number
  gust_mph: number
  rain_in_hr: number
  snow_in_hr: number
  level: RiskLevel
  driver: 'wind' | 'gusts' | 'rain' | 'snow' | 'load'
  wind_basis: 'sustained' | 'gusts'
}

export interface RouteOption {
  id: string
  geometry: [number, number][]
  distance_mi: number
  duration_s: number
  checkpoints: Checkpoint[]
  miles_by_level: Record<RiskLevel, number>
  avg_risk: number
}

export interface PlanResponse {
  routes: RouteOption[]
  recommended_id: string
  reason: string
}
