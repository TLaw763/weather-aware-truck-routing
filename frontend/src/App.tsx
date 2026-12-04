import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { planTrip } from './api/client'
import MapView from './components/MapView'
import RouteCards from './components/RouteCards'
import TripForm from './components/TripForm'

export default function App() {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [hoveredId, setHoveredId] = useState<string | null>(null)
  const plan = useMutation({
    mutationFn: planTrip,
    onSuccess: (data) => setSelectedId(data.recommended_id),
  })

  return (
    <div className="flex h-full flex-col md:flex-row">
      <aside className="order-2 w-full shrink-0 overflow-y-auto border-r border-slate-200 bg-white p-4 md:order-1 md:w-[400px]">
        <header className="mb-4">
          <h1 className="text-lg font-semibold text-slate-900">Weather-Aware Truck Routing</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Compare three truck routes by the weather you'll meet on the way.
          </p>
        </header>

        <TripForm onSubmit={(req) => plan.mutate(req)} loading={plan.isPending} />

        <div className="mt-5" aria-live="polite">
          {plan.isError && (
            <div role="alert" className="rounded-2xl bg-red-50 p-3 text-sm text-red-800 ring-1 ring-red-200">
              {plan.error.message}
            </div>
          )}
          {plan.data && !plan.isPending && (
            <RouteCards
              plan={plan.data}
              selectedId={selectedId}
              hoveredId={hoveredId}
              onSelect={setSelectedId}
              onHover={setHoveredId}
            />
          )}
        </div>
      </aside>

      <main className="relative order-1 h-[45vh] shrink-0 md:order-2 md:h-auto md:flex-1">
        <MapView
          plan={plan.data}
          selectedId={selectedId}
          hoveredId={hoveredId}
          onSelect={setSelectedId}
          onHoverRoute={setHoveredId}
        />
        {plan.isPending && (
          <div className="pointer-events-none absolute inset-x-0 top-4 flex justify-center">
            <div className="flex items-center gap-2 rounded-full bg-white px-4 py-2 text-sm text-slate-700 shadow ring-1 ring-black/5">
              <span className="h-3 w-3 animate-spin rounded-full border-2 border-slate-300 border-t-slate-900" />
              Routing and checking the forecast along each route…
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
