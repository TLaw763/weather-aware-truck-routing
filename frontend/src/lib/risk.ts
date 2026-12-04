import type { ExpressionSpecification } from 'maplibre-gl'
import type { Checkpoint, RiskLevel } from '../types/api'

export const RISK_LEVELS: RiskLevel[] = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL']

// Green for Low, then the warm ramp shifted down one step (gold -> orange -> red-orange -> deep red).
export const RISK_COLOR: Record<RiskLevel, string> = {
  LOW: '#3f9b5c',
  MODERATE: '#cfa52a',
  HIGH: '#dd7a2b',
  SEVERE: '#c9452a',
  NO_TRAVEL: '#981b2c',
}

export const RISK_LABEL: Record<RiskLevel, string> = {
  LOW: 'Low',
  MODERATE: 'Moderate',
  HIGH: 'High',
  SEVERE: 'Severe',
  NO_TRAVEL: 'No Travel',
}

// Text on a filled risk chip: dark on the light steps, white on the rest.
export const RISK_TEXT: Record<RiskLevel, string> = {
  LOW: '#ffffff',
  MODERATE: '#1d2433',
  HIGH: '#1d2433',
  SEVERE: '#ffffff',
  NO_TRAVEL: '#ffffff',
}

export const ALT_ROUTE_COLOR = '#8a94a6'

export const riskColorExpression: ExpressionSpecification = [
  'match',
  ['get', 'level'],
  ...RISK_LEVELS.flatMap((l) => [l, RISK_COLOR[l]]),
  ALT_ROUTE_COLOR,
] as unknown as ExpressionSpecification

/** What set the checkpoint's level, e.g. "Gusts 47 mph with 35,000 lb load". */
export function describeDriver(cp: Checkpoint, loadLbs: number): string {
  const windMph = cp.wind_basis === 'gusts' ? cp.gust_mph : cp.wind_mph
  const windWord = cp.wind_basis === 'gusts' ? 'Gusts' : 'Wind'
  switch (cp.driver) {
    case 'rain':
      return `Rain ${cp.rain_in_hr.toFixed(2)} in/hr`
    case 'snow':
      return `Snow ${cp.snow_in_hr.toFixed(2)} in/hr`
    case 'gusts':
      return `Gusts ${Math.round(cp.gust_mph)} mph`
    case 'load':
      return `${windWord} ${Math.round(windMph)} mph with ${loadLbs.toLocaleString()} lb load`
    default:
      return `${windWord} ${Math.round(windMph)} mph`
  }
}
