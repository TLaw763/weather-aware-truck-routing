import { formatDuration, formatEta, formatMiles } from '../lib/format'
import { RISK_COLOR, RISK_LABEL, RISK_TEXT, describeDriver } from '../lib/risk'
import type { PlanResponse, RouteOption } from '../types/api'
import { InlineLegend } from './Legend'
import RiskBar from './RiskBar'

interface Props {
  plan: PlanResponse
  selectedId: string | null
  hoveredId: string | null
  onSelect: (id: string) => void
  onHover: (id: string | null) => void
}

export default function RouteCards({ plan, selectedId, hoveredId, onSelect, onHover }: Props) {
  const routes = [...plan.routes].sort((a, b) => a.rank - b.rank)
  return (
    <section aria-label="Route options" className="space-y-3">
      <div className="lg:hidden">
        <InlineLegend />
      </div>
      <div className="rounded-2xl bg-slate-50 p-3 text-sm text-slate-700 ring-1 ring-slate-200">
        <span className="font-medium text-slate-900">Recommended: </span>
        {plan.reason}
      </div>
      {plan.warnings.map((w) => (
        <div key={w} role="alert" className="rounded-2xl bg-red-50 p-3 text-sm text-red-800 ring-1 ring-red-200">
          ⚠ {w}
        </div>
      ))}
      {routes.map((r) => (
        <RouteCard
          key={r.id}
          route={r}
          loadLbs={plan.load_lbs}
          selected={r.id === selectedId}
          hovered={r.id === hoveredId}
          onSelect={() => onSelect(r.id)}
          onHover={(on) => onHover(on ? r.id : null)}
        />
      ))}
    </section>
  )
}

interface CardProps {
  route: RouteOption
  loadLbs: number
  selected: boolean
  hovered: boolean
  onSelect: () => void
  onHover: (on: boolean) => void
}

function RouteCard({ route: r, loadLbs, selected, hovered, onSelect, onHover }: CardProps) {
  const m = r.miles_by_level
  const ring = selected
    ? 'ring-2 ring-slate-900'
    : hovered
      ? 'ring-2 ring-slate-400'
      : 'ring-1 ring-slate-200'

  return (
    <article
      className={`cursor-pointer rounded-lg bg-white p-3 shadow-sm transition-shadow ${ring}`}
      onClick={onSelect}
      onMouseEnter={() => onHover(true)}
      onMouseLeave={() => onHover(false)}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          onSelect()
        }
      }}
      tabIndex={0}
      aria-pressed={selected}
      aria-label={`${r.name}${r.recommended ? ', recommended' : ''}`}
    >
      <header className="flex items-center gap-2">
        <h3 className="font-semibold text-slate-900">{r.name}</h3>
        {r.recommended && (
          <span className="rounded-full bg-slate-900 px-2 py-0.5 text-[11px] font-medium text-white">
            ✓ Recommended
          </span>
        )}
        {r.blocked && (
          <span
            className="rounded-full px-2 py-0.5 text-[11px] font-medium"
            style={{ backgroundColor: RISK_COLOR.NO_TRAVEL, color: RISK_TEXT.NO_TRAVEL }}
          >
            ⛔ No Travel
          </span>
        )}
        <span className="ml-auto text-xs text-slate-400">#{r.rank}</span>
      </header>
      {r.roads.length > 0 && (
        <p className="mt-0.5 truncate text-xs text-slate-500">via {r.roads.join(' · ')}</p>
      )}
      {!r.truck_profile && (
        <p className="mt-1 text-xs text-amber-700">Car routing (truck service unavailable)</p>
      )}

      <dl className="mt-2 grid grid-cols-3 gap-2 text-sm">
        <Stat label="Distance" value={formatMiles(r.distance_mi)} />
        <Stat label="Drive time" value={formatDuration(r.duration_s)} />
        <Stat label="Arrive" value={formatEta(r.arrival_at)} />
      </dl>

      <div className="mt-3">
        <RiskBar milesByLevel={m} />
        <p className="mt-1.5 text-xs text-slate-600">
          {m.NO_TRAVEL > 0 && <>No Travel {formatMiles(m.NO_TRAVEL)} · </>}
          Severe {formatMiles(m.SEVERE)} · High {formatMiles(m.HIGH)} · Avg risk{' '}
          {r.avg_risk.toFixed(2)}
        </p>
      </div>

      {selected && <CheckpointTable route={r} loadLbs={loadLbs} />}
    </article>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[11px] uppercase tracking-wide text-slate-400">{label}</dt>
      <dd className="font-medium text-slate-900">{value}</dd>
    </div>
  )
}

function CheckpointTable({ route, loadLbs }: { route: RouteOption; loadLbs: number }) {
  return (
    <details className="mt-3 text-xs" onClick={(e) => e.stopPropagation()}>
      <summary className="cursor-pointer text-slate-600 hover:text-slate-900">
        {route.checkpoints.length} checkpoints
      </summary>
      <table className="mt-2 w-full text-left">
        <thead className="text-slate-400">
          <tr>
            <th className="py-1 font-normal">Mile</th>
            <th className="py-1 font-normal">ETA</th>
            <th className="py-1 font-normal">Risk</th>
            <th className="py-1 font-normal">Cause</th>
          </tr>
        </thead>
        <tbody className="text-slate-700">
          {route.checkpoints.map((cp) => (
            <tr key={cp.mile} className="border-t border-slate-100">
              <td className="py-1 tabular-nums">{Math.round(cp.mile)}</td>
              <td className="py-1 whitespace-nowrap">{formatEta(cp.eta)}</td>
              <td className="py-1">
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full" style={{ backgroundColor: RISK_COLOR[cp.level] }} />
                  {RISK_LABEL[cp.level]}
                </span>
              </td>
              <td className="py-1">{describeDriver(cp, loadLbs)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  )
}
