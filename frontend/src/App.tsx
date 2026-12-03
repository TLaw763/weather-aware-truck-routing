import { useQuery } from '@tanstack/react-query'
import { getHealth } from './api/client'
import MapView from './components/MapView'

export default function App() {
  const health = useQuery({ queryKey: ['health'], queryFn: getHealth })

  return (
    <div className="flex h-full flex-col md:flex-row">
      <aside className="w-full shrink-0 overflow-y-auto border-r border-slate-200 bg-white p-4 md:w-96">
        <h1 className="text-lg font-semibold text-slate-900">Weather-Aware Truck Routing</h1>
        <p className="mt-1 text-sm text-slate-500">
          Plan the safest route for your load, departure time and the weather along the way.
        </p>
        {/* TripForm and RouteCards go here (milestone 4) */}
        <p className="mt-6 text-xs text-slate-400">
          API:{' '}
          {health.isPending ? 'checking…' : health.isError ? 'unreachable' : health.data.status}
        </p>
      </aside>
      <main className="relative min-h-[50vh] flex-1">
        <MapView />
      </main>
    </div>
  )
}
