import { useMutation, useQuery } from '@tanstack/react-query'
import { Suspense, lazy, useEffect, useRef, useState } from 'react'
import { fetchHeatmap, planTrip } from './api/client'
import { EmptyMapIntro, MapPlaceholder, RouteCardsSkeleton } from './components/States'
import RouteCards from './components/RouteCards'
import TimeSlider from './components/TimeSlider'
import TripForm from './components/TripForm'
import { thin } from './lib/timeline'

// MapLibre is most of the bundle: load it in its own chunk so the form shows first.
const MapView = lazy(() => import('./components/MapView'))

export default function App() {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [hoveredId, setHoveredId] = useState<string | null>(null)
  const [hour, setHour] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [showHeat, setShowHeat] = useState(true)
  const plan = useMutation({
    mutationFn: planTrip,
    onSuccess: (data) => {
      setSelectedId(data.recommended_id)
      setHour(0)
      setPlaying(false)
    },
  })

  // On phones the results sit under the form: bring them into view when a plan arrives.
  const resultsRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (plan.isSuccess && window.matchMedia('(max-width: 767px)').matches) {
      resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }, [plan.isSuccess, plan.data])

  // The area forecast loads after the routes, so it never delays them.
  const planData = plan.isPending ? undefined : plan.data
  const heat = useQuery({
    queryKey: ['heatmap', planData?.departure_at, planData?.routes.map((r) => r.id + r.distance_mi).join()],
    enabled: !!planData,
    staleTime: 10 * 60_000,
    retry: false, // a retry would only spend more of the weather quota; the slider offers one
    queryFn: ({ signal }) =>
      fetchHeatmap(
        {
          routes: planData!.routes.map((r) => thin(r.geometry)),
          start_at: planData!.departure_at,
          load_lbs: planData!.load_lbs,
          score_gusts: planData!.score_gusts,
        },
        signal,
      ),
  })

  return (
    <div className="flex h-full flex-col md:flex-row">
      <aside className="order-2 w-full min-h-0 flex-1 overflow-y-auto border-r border-slate-200 bg-white p-4 md:order-1 md:w-[340px] md:flex-none lg:w-[400px]">
        <header className="mb-4">
          <h1 className="text-lg font-semibold text-slate-900">Weather-Aware Truck Routing</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Compare three truck routes by the weather you'll meet on the way.
          </p>
        </header>

        <TripForm onSubmit={(req) => plan.mutate(req)} loading={plan.isPending} />

        <div ref={resultsRef} className="mt-5 scroll-mt-4" aria-live="polite" aria-busy={plan.isPending}>
          {plan.isPending && <RouteCardsSkeleton />}
          {plan.isError && (
            <div
              role="alert"
              className="flex items-start justify-between gap-3 rounded-2xl bg-red-50 p-3 text-sm text-red-800 ring-1 ring-red-200"
            >
              <span>{plan.error.message}</span>
              <button
                type="button"
                onClick={() => plan.variables && plan.mutate(plan.variables)}
                className="shrink-0 rounded-full bg-white px-3 py-0.5 text-xs font-medium text-red-800 ring-1 ring-red-200 hover:ring-red-400"
              >
                Retry
              </button>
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
        <Suspense fallback={<MapPlaceholder />}>
          <MapView
            plan={plan.data}
            selectedId={selectedId}
            hoveredId={hoveredId}
            onSelect={setSelectedId}
            onHoverRoute={setHoveredId}
            heatmap={showHeat ? heat.data : undefined}
            hour={hour}
            showTruck={!!heat.data}
          />
        </Suspense>
        {!plan.data && !plan.isPending && <EmptyMapIntro />}
        {planData && (
          <div className="pointer-events-none absolute inset-x-3 bottom-9 flex justify-center md:bottom-6 lg:left-48">
            <TimeSlider
              startAt={heat.data?.start_at}
              hours={heat.data?.hours ?? 48}
              hour={hour}
              onHour={setHour}
              playing={playing}
              onPlaying={setPlaying}
              showLayer={showHeat}
              onShowLayer={setShowHeat}
              status={heat.isError ? 'error' : heat.data ? 'ready' : 'loading'}
              error={heat.error?.message}
              onRetry={() => heat.refetch()}
            />
          </div>
        )}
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
