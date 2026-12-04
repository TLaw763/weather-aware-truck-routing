/** Placeholder, loading and empty states. */

export function MapPlaceholder() {
  return (
    <div className="absolute inset-0 flex items-center justify-center bg-slate-100" aria-label="Loading map">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-slate-300 border-t-slate-600" />
    </div>
  )
}

/** Shown over the map before the first plan. */
export function EmptyMapIntro() {
  return (
    <div className="pointer-events-none absolute inset-0 hidden items-center justify-center p-6 md:flex">
      <div className="pointer-events-auto max-w-sm rounded-3xl bg-white/95 p-5 text-sm text-slate-600 shadow-lg ring-1 ring-black/5">
        <h2 className="mb-2 text-base font-semibold text-slate-900">Plan a trip to compare routes</h2>
        <ol className="list-decimal space-y-1 pl-5">
          <li>Pick an origin and destination, or try an example trip.</li>
          <li>Set the departure time and the truck's load.</li>
          <li>
            You'll get three truck routes, coloured by the weather risk at the time the truck reaches
            each point, and the safest one picked out.
          </li>
        </ol>
        <p className="mt-3 text-xs text-slate-500">
          Then use the time slider to see the forecast around the routes for the next 48 hours.
        </p>
      </div>
    </div>
  )
}

/** Three grey cards with the same shape as the route cards, while a plan is computing. */
export function RouteCardsSkeleton() {
  return (
    <div className="space-y-3" aria-label="Loading routes">
      <div className="h-14 animate-pulse rounded-2xl bg-slate-100" />
      {[0, 1, 2].map((i) => (
        <div key={i} className="animate-pulse rounded-lg bg-white p-3 shadow-sm ring-1 ring-slate-200">
          <div className="mb-2 h-4 w-24 rounded-full bg-slate-200" />
          <div className="mb-3 h-3 w-40 rounded-full bg-slate-100" />
          <div className="mb-3 grid grid-cols-3 gap-3">
            {[0, 1, 2].map((j) => (
              <div key={j} className="h-6 rounded-full bg-slate-100" />
            ))}
          </div>
          <div className="h-2.5 rounded-full bg-slate-200" />
        </div>
      ))}
    </div>
  )
}
