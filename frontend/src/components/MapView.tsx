import type { Feature, FeatureCollection, LineString, Point } from 'geojson'
import { setWorkerUrl } from 'maplibre-gl'
// Vite serves/bundles the worker file and gives us its URL. Without this, MapLibre looks for
// the worker next to its own module, which isn't there in Vite's pre-bundled dev copy.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Map, {
  Layer,
  type MapLayerMouseEvent,
  type MapRef,
  Marker,
  NavigationControl,
  Popup,
  Source,
} from 'react-map-gl/maplibre'
import { formatEta } from '../lib/format'
import { ALT_ROUTE_COLOR, RISK_COLOR, RISK_LABEL, describeDriver, riskColorExpression } from '../lib/risk'
import type { Checkpoint, PlanResponse } from '../types/api'
import Legend from './Legend'

// Free vector tiles, no key needed.
const MAP_STYLE = 'https://tiles.openfreemap.org/styles/liberty'
const INITIAL_VIEW = { longitude: -98.5, latitude: 39.5, zoom: 3.6 }
const FONT = ['Noto Sans Bold']

setWorkerUrl(workerUrl)

interface Props {
  plan: PlanResponse | undefined
  selectedId: string | null
  hoveredId: string | null
  onSelect: (id: string) => void
  onHoverRoute: (id: string | null) => void
}

type HoverInfo = { checkpoint: Checkpoint; routeName: string }

export default function MapView({ plan, selectedId, hoveredId, onSelect, onHoverRoute }: Props) {
  const mapRef = useRef<MapRef>(null)
  const [hoverCp, setHoverCp] = useState<HoverInfo | null>(null)
  const [cursor, setCursor] = useState<string>('')

  const selected = plan?.routes.find((r) => r.id === selectedId)

  // All routes as plain lines; the selected one is drawn again on top in risk colours.
  const routesGeo = useMemo<FeatureCollection<LineString>>(
    () => ({
      type: 'FeatureCollection',
      features: (plan?.routes ?? []).map((r) => ({
        type: 'Feature',
        properties: { id: r.id, name: r.name },
        geometry: { type: 'LineString', coordinates: r.geometry },
      })),
    }),
    [plan],
  )

  const segmentsGeo = useMemo<FeatureCollection<LineString>>(
    () => ({
      type: 'FeatureCollection',
      features: (selected?.segments ?? []).map((s) => ({
        type: 'Feature',
        properties: { level: s.level },
        geometry: { type: 'LineString', coordinates: s.coords },
      })),
    }),
    [selected],
  )

  const checkpointsGeo = useMemo<FeatureCollection<Point>>(
    () => ({
      type: 'FeatureCollection',
      features: (selected?.checkpoints ?? []).map(
        (cp, i): Feature<Point> => ({
          type: 'Feature',
          properties: { i, level: cp.level },
          geometry: { type: 'Point', coordinates: [cp.lng, cp.lat] },
        }),
      ),
    }),
    [selected],
  )

  // One label per route at the point halfway along it (by distance).
  const labelsGeo = useMemo<FeatureCollection<Point>>(
    () => ({
      type: 'FeatureCollection',
      features: (plan?.routes ?? []).map((r) => ({
        type: 'Feature',
        properties: { id: r.id, name: r.name },
        geometry: { type: 'Point', coordinates: halfwayPoint(r.geometry) },
      })),
    }),
    [plan],
  )

  // Fit the map to all routes whenever a new plan arrives.
  useEffect(() => {
    if (!plan || !mapRef.current) return
    let [minX, minY, maxX, maxY] = [180, 90, -180, -90]
    for (const r of plan.routes)
      for (const [x, y] of r.geometry) {
        minX = Math.min(minX, x)
        minY = Math.min(minY, y)
        maxX = Math.max(maxX, x)
        maxY = Math.max(maxY, y)
      }
    mapRef.current.fitBounds(
      [
        [minX, minY],
        [maxX, maxY],
      ],
      { padding: { top: 60, bottom: 60, left: 60, right: 60 }, duration: 800 },
    )
  }, [plan])

  const onMouseMove = useCallback(
    (e: MapLayerMouseEvent) => {
      const cpFeature = e.features?.find((f) => f.layer.id === 'checkpoints')
      const routeFeature = e.features?.find((f) => f.layer.id === 'routes-hit')
      if (cpFeature && selected) {
        setHoverCp({ checkpoint: selected.checkpoints[cpFeature.properties.i], routeName: selected.name })
      } else {
        setHoverCp(null)
      }
      onHoverRoute(routeFeature ? (routeFeature.properties.id as string) : null)
      setCursor(cpFeature || routeFeature ? 'pointer' : '')
    },
    [selected, onHoverRoute],
  )

  const onClick = useCallback(
    (e: MapLayerMouseEvent) => {
      const routeFeature = e.features?.find((f) => f.layer.id === 'routes-hit')
      if (routeFeature) onSelect(routeFeature.properties.id as string)
    },
    [onSelect],
  )

  return (
    <Map
      ref={mapRef}
      initialViewState={INITIAL_VIEW}
      mapStyle={MAP_STYLE}
      style={{ position: 'absolute', inset: 0 }}
      interactiveLayerIds={plan ? ['checkpoints', 'routes-hit'] : []}
      onMouseMove={onMouseMove}
      onMouseLeave={() => {
        setHoverCp(null)
        onHoverRoute(null)
        setCursor('')
      }}
      onClick={onClick}
      cursor={cursor}
      attributionControl={{ compact: true }}
      onLoad={(e) => {
        // Dev only: lets the browser smoke test find checkpoints on screen.
        if (import.meta.env.DEV) Object.assign(window, { __map: e.target })
      }}
    >
      <NavigationControl position="top-right" />

      <Source id="routes" type="geojson" data={routesGeo}>
        <Layer
          id="routes-alt"
          type="line"
          filter={['!=', ['get', 'id'], selectedId ?? '']}
          layout={{ 'line-cap': 'round', 'line-join': 'round' }}
          paint={{
            'line-color': ALT_ROUTE_COLOR,
            'line-width': ['case', ['==', ['get', 'id'], hoveredId ?? ''], 6, 4],
            'line-opacity': ['case', ['==', ['get', 'id'], hoveredId ?? ''], 1, 0.75],
          }}
        />
        {/* Wide invisible line: easier to hover and click than a 4px one. */}
        <Layer id="routes-hit" type="line" paint={{ 'line-color': '#000', 'line-opacity': 0, 'line-width': 18 }} />
        <Layer
          id="routes-casing"
          type="line"
          filter={['==', ['get', 'id'], selectedId ?? '']}
          layout={{ 'line-cap': 'round', 'line-join': 'round' }}
          paint={{ 'line-color': '#ffffff', 'line-width': 10 }}
        />
      </Source>

      <Source id="segments" type="geojson" data={segmentsGeo}>
        <Layer
          id="segments"
          type="line"
          layout={{ 'line-cap': 'round', 'line-join': 'round' }}
          paint={{ 'line-color': riskColorExpression, 'line-width': 6 }}
        />
      </Source>

      <Source id="checkpoints" type="geojson" data={checkpointsGeo}>
        <Layer
          id="checkpoints"
          type="circle"
          paint={{
            'circle-color': riskColorExpression,
            'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 2.5, 6, 4, 10, 7],
            'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 3, 1, 6, 2],
            'circle-stroke-color': '#ffffff',
          }}
        />
      </Source>

      {/* Route names on the lines, so routes aren't told apart by colour alone. */}
      <Source id="route-labels" type="geojson" data={labelsGeo}>
        <Layer
          id="route-labels"
          type="symbol"
          layout={{
            'text-field': ['get', 'name'],
            'text-font': FONT,
            'text-size': 13,
            'text-allow-overlap': true,
            'text-ignore-placement': true,
          }}
          paint={{ 'text-color': '#1d2433', 'text-halo-color': '#ffffff', 'text-halo-width': 2 }}
        />
      </Source>

      {plan && (
        <>
          <Marker longitude={plan.origin.lng} latitude={plan.origin.lat}>
            <EndpointPin label="Start" />
          </Marker>
          <Marker longitude={plan.destination.lng} latitude={plan.destination.lat}>
            <EndpointPin label="End" />
          </Marker>
        </>
      )}

      {hoverCp && plan && (
        <Popup
          longitude={hoverCp.checkpoint.lng}
          latitude={hoverCp.checkpoint.lat}
          closeButton={false}
          closeOnClick={false}
          offset={12}
          maxWidth="260px"
        >
          <CheckpointPopup info={hoverCp} loadLbs={plan.load_lbs} scoreGusts={plan.score_gusts} />
        </Popup>
      )}

      {plan && (
        <div className="absolute bottom-6 left-3 hidden md:block">
          <Legend />
        </div>
      )}
    </Map>
  )
}

/** The point halfway along a line, measured in (latitude-corrected) degrees. */
function halfwayPoint(coords: [number, number][]): [number, number] {
  const k = Math.cos((coords[0][1] * Math.PI) / 180)
  const seg = coords.slice(1).map(([x, y], i) => Math.hypot((x - coords[i][0]) * k, y - coords[i][1]))
  let remaining = seg.reduce((a, b) => a + b, 0) / 2
  for (let i = 0; i < seg.length; i++) {
    if (remaining <= seg[i] && seg[i] > 0) {
      const f = remaining / seg[i]
      const [x0, y0] = coords[i]
      const [x1, y1] = coords[i + 1]
      return [x0 + f * (x1 - x0), y0 + f * (y1 - y0)]
    }
    remaining -= seg[i]
  }
  return coords[coords.length - 1]
}

function EndpointPin({ label }: { label: string }) {
  return (
    <div className="rounded-full bg-slate-900 px-2 py-0.5 text-[11px] font-semibold text-white shadow ring-2 ring-white">
      {label}
    </div>
  )
}

function CheckpointPopup({ info, loadLbs, scoreGusts }: { info: HoverInfo; loadLbs: number; scoreGusts: boolean }) {
  const cp = info.checkpoint
  return (
    <div className="text-xs text-slate-700">
      <div className="mb-1 flex items-center gap-1.5">
        <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: RISK_COLOR[cp.level] }} />
        <span className="font-semibold text-slate-900">{RISK_LABEL[cp.level]}</span>
        <span className="text-slate-500">— {describeDriver(cp, loadLbs)}</span>
      </div>
      <div className="text-slate-500">
        {info.routeName} · mile {Math.round(cp.mile)} · ETA {formatEta(cp.eta)}
      </div>
      <table className="mt-1.5 w-full">
        <tbody>
          <tr>
            <td className="pr-3 text-slate-500">Wind</td>
            <td className="tabular-nums">{Math.round(cp.wind_mph)} mph</td>
          </tr>
          <tr>
            <td className="pr-3 text-slate-500">Gusts{scoreGusts ? '' : ' (not scored)'}</td>
            <td className="tabular-nums">{Math.round(cp.gust_mph)} mph</td>
          </tr>
          <tr>
            <td className="pr-3 text-slate-500">Rain</td>
            <td className="tabular-nums">{cp.rain_in_hr.toFixed(2)} in/hr</td>
          </tr>
          <tr>
            <td className="pr-3 text-slate-500">Snow</td>
            <td className="tabular-nums">{cp.snow_in_hr.toFixed(2)} in/hr</td>
          </tr>
        </tbody>
      </table>
    </div>
  )
}
