import { describe, expect, it } from 'vitest'
import type { Checkpoint, RouteOption } from '../types/api'
import { mileAt, pointAlong, thin, truckPosition } from './timeline'

const T0 = Date.parse('2026-12-04T14:00:00Z')
const cp = (mile: number, hours: number) =>
  ({ mile, eta: new Date(T0 + hours * 3_600_000).toISOString() }) as Checkpoint
const route = {
  distance_mi: 100,
  geometry: [
    [0, 0],
    [1, 0],
  ],
  checkpoints: [cp(0, 0), cp(50, 1), cp(100, 3)],
} as unknown as RouteOption

describe('timeline', () => {
  it('interpolates miles between checkpoint ETAs', () => {
    expect(mileAt(route, T0 - 1)).toBe(0)
    expect(mileAt(route, T0 + 0.5 * 3_600_000)).toBeCloseTo(25)
    expect(mileAt(route, T0 + 2 * 3_600_000)).toBeCloseTo(75)
    expect(mileAt(route, T0 + 10 * 3_600_000)).toBe(100)
  })

  it('places the truck along the geometry', () => {
    expect(truckPosition(route, T0 + 2 * 3_600_000)[0]).toBeCloseTo(0.75)
    expect(pointAlong(route.geometry, 2)).toEqual([1, 0])
  })

  it('thins long lines but keeps both ends', () => {
    const line = Array.from({ length: 5000 }, (_, i) => [i, 0] as [number, number])
    const out = thin(line, 1500)
    expect(out.length).toBeLessThanOrEqual(1501)
    expect(out[0]).toEqual([0, 0])
    expect(out[out.length - 1]).toEqual([4999, 0])
  })
})
