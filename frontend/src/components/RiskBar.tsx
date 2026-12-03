import { RISK_COLOR, RISK_LABEL, RISK_LEVELS } from '../lib/risk'
import type { RiskLevel } from '../types/api'

interface Props {
  milesByLevel: Record<RiskLevel, number>
}

/** Stacked bar of route miles per risk level (2px gaps between segments, rounded ends). */
export default function RiskBar({ milesByLevel }: Props) {
  const total = RISK_LEVELS.reduce((sum, l) => sum + milesByLevel[l], 0) || 1
  const parts = RISK_LEVELS.filter((l) => milesByLevel[l] > 0)
  const label = parts.map((l) => `${RISK_LABEL[l]} ${Math.round(milesByLevel[l])} mi`).join(', ')

  return (
    <div className="flex h-2.5 w-full gap-0.5" role="img" aria-label={`Miles by risk: ${label}`}>
      {parts.map((l) => (
        <div
          key={l}
          title={`${RISK_LABEL[l]}: ${Math.round(milesByLevel[l])} mi`}
          className="h-full rounded-sm first:rounded-l last:rounded-r"
          style={{
            width: `${(milesByLevel[l] / total) * 100}%`,
            minWidth: 4,
            backgroundColor: RISK_COLOR[l],
          }}
        />
      ))}
    </div>
  )
}
