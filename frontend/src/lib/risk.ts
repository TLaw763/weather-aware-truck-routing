import type { ExpressionSpecification } from 'maplibre-gl'
import type { Checkpoint, RiskLevel } from '../types/api'

export const RISK_LEVELS: RiskLevel[] = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL']

// Ordinal warm ramp, light -> dark. Validated with the dataviz palette checker (--ordinal):
// monotone lightness, visible step gaps, lightest step clears 2:1 on a light surface.
export const RISK_COLOR: Record<RiskLevel, string> = {
  LOW: '#cfa52a',
  MODERATE: '#dd7a2b',
  HIGH: '#c9452a',
  SEVERE: '#981b2c',
  NO_TRAVEL: '#46102f',
}

export const RISK_LABEL: Record<RiskLevel, string> = {
  LOW: 'Low',
  MODERATE: 'Moderate',
  HIGH: 'High',
  SEVERE: 'Severe',
  NO_TRAVEL: 'No Travel',
}

// Text on a filled risk chip: dark on the two light steps, white on the rest.
export const RISK_TEXT: Record<RiskLevel, string> = {
  LOW: '#1d2433',
  MODERATE: '#1d2433',
  HIGH: '#ffffff',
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
