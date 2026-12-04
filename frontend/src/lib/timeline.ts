import type { LngLat, RouteOption } from '../types/api'

export const HOUR_MS = 3_600_000
const MAX_POINTS_PER_ROUTE = 1_500 // the heatmap endpoint accepts up to 2,000

/** Every n-th vertex (always keeping the last), enough to describe the corridor. */
export function thin(coords: LngLat[], max = MAX_POINTS_PER_ROUTE): LngLat[] {
  if (coords.length <= max) return coords
  const step = Math.ceil(coords.length / max)
  const out = coords.filter((_, i) => i % step === 0)
  if (out[out.length - 1] !== coords[coords.length - 1]) out.push(coords[coords.length - 1])
  return out
}

/** Miles driven at time t, from the checkpoints' (mile, eta) pairs. */
export function mileAt(route: RouteOption, t: number): number {
  const cps = route.checkpoints
  if (!cps.length) return 0
  const times = cps.map((c) => Date.parse(c.eta))
  if (t <= times[0]) return cps[0].mile
  for (let i = 1; i < cps.length; i++) {
    if (t <= times[i]) {
      const f = times[i] > times[i - 1] ? (t - times[i - 1]) / (times[i] - times[i - 1]) : 1
      return cps[i - 1].mile + f * (cps[i].mile - cps[i - 1].mile)
    }
  }
  return cps[cps.length - 1].mile
}

/** The point a given share (0..1) of the way along a line, by latitude-corrected length. */
export function pointAlong(coords: LngLat[], share: number): LngLat {
  if (coords.length < 2 || share <= 0) return coords[0]
  if (share >= 1) return coords[coords.length - 1]
  const k = Math.cos((coords[0][1] * Math.PI) / 180)
  const seg = coords.slice(1).map(([x, y], i) => Math.hypot((x - coords[i][0]) * k, y - coords[i][1]))
  let remaining = seg.reduce((a, b) => a + b, 0) * share
  for (let i = 0; i < seg.length; i++) {
    if (remaining <= seg[i] && seg[i] > 0) {
      const f = remaining / seg[i]
      const [x0, y0] = coords[i]
      const [x1, y1] = coords[i + 1]
      return [x0 + f * (x1 - x0), y0 + f * (y1 - y0)]
    }
    remaining -= seg[i]
  }
  return coords[coords.length - 1]
}

/** Where the truck is on the route at time t (start before departure, end after arrival). */
export function truckPosition(route: RouteOption, t: number): LngLat {
  return pointAlong(route.geometry, route.distance_mi > 0 ? mileAt(route, t) / route.distance_mi : 0)
}
