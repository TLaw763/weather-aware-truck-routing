import { useEffect, useRef } from 'react'
import { formatEta } from '../lib/format'
import { HOUR_MS } from '../lib/timeline'

const STEP_MS = 450 // playback: one forecast hour per step

interface Props {
  startAt: string | undefined // first hour of the heatmap; undefined while loading
  hours: number
  hour: number
  onHour: (h: number) => void
  playing: boolean
  onPlaying: (p: boolean) => void
  showLayer: boolean
  onShowLayer: (v: boolean) => void
  status: 'loading' | 'error' | 'ready'
  error?: string
  onRetry: () => void
}

/** Floating bar over the map: scrub or play through the next 48 hours of forecast. */
export default function TimeSlider(p: Props) {
  const { hour, hours, onHour, playing, onPlaying } = p

  // Advance one hour every STEP_MS while playing (requestAnimationFrame, throttled).
  const hourRef = useRef(hour)
  useEffect(() => {
    hourRef.current = hour
  }, [hour])
  useEffect(() => {
    if (!playing) return
    let raf = 0
    let last = performance.now()
    const tick = (now: number) => {
      if (now - last >= STEP_MS) {
        last = now
        const next = hourRef.current + 1
        if (next > hours) {
          onPlaying(false)
          return
        }
        onHour(next)
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [playing, hours, onHour, onPlaying])

  const ready = p.status === 'ready' && p.startAt
  const time = ready ? formatEta(new Date(Date.parse(p.startAt!) + hour * HOUR_MS).toISOString()) : ''

  return (
    <div className="pointer-events-auto flex w-full max-w-xl items-center gap-3 rounded-full bg-white/95 py-2 pr-4 pl-2 text-sm text-slate-700 shadow-lg ring-1 ring-black/5">
      <button
        type="button"
        disabled={!ready}
        onClick={() => {
          if (!playing && hour >= hours) onHour(0)
          onPlaying(!playing)
        }}
        aria-label={playing ? 'Pause' : 'Play forecast'}
        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-40"
      >
        {playing ? (
          <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="currentColor" aria-hidden>
            <rect x="3" y="2" width="3.5" height="12" rx="1.5" />
            <rect x="9.5" y="2" width="3.5" height="12" rx="1.5" />
          </svg>
        ) : (
          <svg viewBox="0 0 16 16" className="ml-0.5 h-3.5 w-3.5" fill="currentColor" aria-hidden>
            <path d="M4 2.5v11a1 1 0 0 0 1.5.86l9-5.5a1 1 0 0 0 0-1.72l-9-5.5A1 1 0 0 0 4 2.5Z" />
          </svg>
        )}
      </button>

      {ready ? (
        <>
          <input
            type="range"
            min={0}
            max={hours}
            step={1}
            value={hour}
            onChange={(e) => {
              onPlaying(false)
              onHour(Number(e.target.value))
            }}
            aria-label="Forecast hour"
            aria-valuetext={`+${hour} hours, ${time}`}
            className="h-1.5 min-w-0 flex-1 cursor-pointer accent-slate-900"
          />
          <span className="w-32 shrink-0 text-right tabular-nums">
            <span className="font-semibold text-slate-900">+{hour}h</span>
            <span className="text-slate-500"> · {time}</span>
          </span>
        </>
      ) : (
        <span className="flex min-w-0 flex-1 items-center gap-2 text-slate-500">
          {p.status === 'error' ? (
            <>
              <span className="truncate" title={p.error}>
                Area forecast unavailable{p.error ? `: ${p.error}` : '.'}
              </span>
              <button
                type="button"
                onClick={p.onRetry}
                className="shrink-0 rounded-full border border-slate-300 px-3 py-0.5 text-xs text-slate-700 hover:border-slate-500"
              >
                Retry
              </button>
            </>
          ) : (
            'Loading the 48-hour area forecast…'
          )}
        </span>
      )}

      <label className="flex shrink-0 cursor-pointer items-center gap-1.5 border-l border-slate-200 pl-3 text-xs text-slate-600">
        <input
          type="checkbox"
          checked={p.showLayer}
          onChange={(e) => p.onShowLayer(e.target.checked)}
          className="accent-slate-900"
        />
        Area
      </label>
    </div>
  )
}
