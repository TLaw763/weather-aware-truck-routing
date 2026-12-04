import { ALT_ROUTE_COLOR, RISK_COLOR, RISK_LABEL, RISK_LEVELS } from '../lib/risk'

export default function Legend() {
  return (
    <div className="rounded-2xl bg-white/95 px-3 py-2 text-xs text-slate-700 shadow ring-1 ring-black/5">
      <div className="mb-1 font-medium text-slate-900">Weather risk</div>
      <ul className="space-y-0.5">
        {RISK_LEVELS.map((l) => (
          <li key={l} className="flex items-center gap-2">
            <span className="h-2.5 w-4 rounded-full" style={{ backgroundColor: RISK_COLOR[l] }} />
            {RISK_LABEL[l]}
          </li>
        ))}
        <li className="flex items-center gap-2 pt-1 text-slate-500">
          <span className="h-0.5 w-4 rounded-full" style={{ backgroundColor: ALT_ROUTE_COLOR }} />
          Other routes
        </li>
      </ul>
    </div>
  )
}

/** One-line legend for small screens, shown in the sidebar instead of over the map. */
export function InlineLegend() {
  return (
    <ul className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600" aria-label="Weather risk legend">
      {RISK_LEVELS.map((l) => (
        <li key={l} className="flex items-center gap-1">
          <span className="h-2 w-3 rounded-full" style={{ backgroundColor: RISK_COLOR[l] }} />
          {RISK_LABEL[l]}
        </li>
      ))}
    </ul>
  )
}
