import { useState } from 'react'
import { defaultDeparture } from '../lib/format'
import type { CheckpointInterval, Place, PlanRequest } from '../types/api'
import PlaceInput from './PlaceInput'

const INTERVALS: CheckpointInterval[] = [10, 25, 50]
const MAX_LOAD_LBS = 80_000
const MAX_DAYS_AHEAD = 15

const EXAMPLES: { name: string; origin: Place; destination: Place }[] = [
  {
    name: 'Dallas → Denver',
    origin: { label: 'Dallas, TX, USA', lng: -96.797, lat: 32.7767 },
    destination: { label: 'Denver, CO, USA', lng: -104.9903, lat: 39.7392 },
  },
  {
    name: 'Chicago → Seattle',
    origin: { label: 'Chicago, IL, USA', lng: -87.6298, lat: 41.8781 },
    destination: { label: 'Seattle, WA, USA', lng: -122.3321, lat: 47.6062 },
  },
  {
    name: 'Salt Lake City → Cheyenne',
    origin: { label: 'Salt Lake City, UT, USA', lng: -111.891, lat: 40.7608 },
    destination: { label: 'Cheyenne, WY, USA', lng: -104.8202, lat: 41.14 },
  },
]

interface Props {
  onSubmit: (req: PlanRequest) => void
  loading: boolean
}

export default function TripForm({ onSubmit, loading }: Props) {
  const [origin, setOrigin] = useState<Place | null>(null)
  const [destination, setDestination] = useState<Place | null>(null)
  const [departure, setDeparture] = useState(defaultDeparture)
  const [load, setLoad] = useState('40000')
  const [interval, setCheckpointInterval] = useState<CheckpointInterval>(25)
  const [scoreGusts, setScoreGusts] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function validate(): string | null {
    if (!origin || !destination) return 'Pick an origin and a destination from the suggestions.'
    const loadLbs = Number(load)
    if (!Number.isFinite(loadLbs) || loadLbs < 0 || loadLbs > MAX_LOAD_LBS)
      return `Load must be between 0 and ${MAX_LOAD_LBS.toLocaleString()} lb.`
    const dep = new Date(departure)
    if (Number.isNaN(dep.getTime())) return 'Enter a departure date and time.'
    if (dep.getTime() < Date.now() - 60 * 60_000) return 'Departure time is in the past.'
    if (dep.getTime() > Date.now() + MAX_DAYS_AHEAD * 86_400_000)
      return `Departure must be within ${MAX_DAYS_AHEAD} days (forecast range).`
    return null
  }

  function submit(e: React.FormEvent) {
    e.preventDefault()
    const problem = validate()
    setError(problem)
    if (problem || !origin || !destination) return
    onSubmit({
      origin,
      destination,
      departure_at: new Date(departure).toISOString(),
      load_lbs: Number(load),
      interval_mi: interval,
      score_gusts: scoreGusts,
    })
  }

  return (
    <form onSubmit={submit} className="space-y-3" noValidate>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} placeholder="City or address" />
      <div className="-my-1 flex justify-end">
        <button
          type="button"
          className="text-xs text-blue-700 hover:underline"
          onClick={() => {
            setOrigin(destination)
            setDestination(origin)
          }}
        >
          ⇅ Swap
        </button>
      </div>
      <PlaceInput
        label="Destination"
        value={destination}
        onChange={setDestination}
        placeholder="City or address"
      />

      <div className="grid grid-cols-[3fr_2fr] gap-3">
        <div>
          <label htmlFor="departure" className="mb-1 block text-xs font-medium text-slate-600">
            Departure
          </label>
          <input
            id="departure"
            type="datetime-local"
            className="w-full rounded-full border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
            value={departure}
            onChange={(e) => setDeparture(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor="load" className="mb-1 block text-xs font-medium text-slate-600">
            Load weight (lb)
          </label>
          <input
            id="load"
            type="number"
            inputMode="numeric"
            min={0}
            max={MAX_LOAD_LBS}
            step={1000}
            className="w-full rounded-full border border-slate-300 px-4 py-2 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
            value={load}
            onChange={(e) => setLoad(e.target.value)}
          />
        </div>
      </div>

      <div className="flex items-end justify-between gap-3">
        <fieldset>
          <legend className="mb-1 text-xs font-medium text-slate-600">Weather every</legend>
          <div className="inline-flex rounded-full border border-slate-300 p-0.5">
            {INTERVALS.map((mi) => (
              <button
                key={mi}
                type="button"
                aria-pressed={interval === mi}
                onClick={() => setCheckpointInterval(mi)}
                className={`rounded-full px-3 py-1 text-sm ${interval === mi ? 'bg-slate-900 text-white' : 'text-slate-700 hover:bg-slate-100'}`}
              >
                {mi} mi
              </button>
            ))}
          </div>
        </fieldset>
        <label className="flex cursor-pointer items-center gap-2 pb-1.5 text-sm text-slate-700">
          <input
            type="checkbox"
            className="h-4 w-4 accent-slate-900"
            checked={scoreGusts}
            onChange={(e) => setScoreGusts(e.target.checked)}
          />
          Score gusts
        </label>
      </div>

      {error && <p className="text-sm text-red-700">{error}</p>}

      <button
        type="submit"
        disabled={loading}
        className="w-full rounded-full bg-slate-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-wait disabled:opacity-60"
      >
        {loading ? 'Checking routes and weather…' : 'Find safest route'}
      </button>

      <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
        Try:
        {EXAMPLES.map((ex) => (
          <button
            key={ex.name}
            type="button"
            className="rounded-full border border-slate-200 px-2 py-0.5 hover:border-slate-400 hover:text-slate-700"
            onClick={() => {
              setOrigin(ex.origin)
              setDestination(ex.destination)
            }}
          >
            {ex.name}
          </button>
        ))}
      </div>
    </form>
  )
}
