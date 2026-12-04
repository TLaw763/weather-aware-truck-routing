import type { Feature, FeatureCollection, LineString, Point } from 'geojson'
import 'maplibre-gl/dist/maplibre-gl.css'
import { type ExpressionSpecification, setWorkerUrl } from 'maplibre-gl'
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
import {
  ALT_ROUTE_COLOR,
  RISK_COLOR,
  RISK_LABEL,
  RISK_LEVELS,
  describeDriver,
  riskColorExpression,
} from '../lib/risk'
import { HOUR_MS, mileAt, pointAlong, truckPosition } from '../lib/timeline'
import type { Checkpoint, HeatmapResponse, PlanResponse } from '../types/api'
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
  heatmap: HeatmapResponse | undefined // area forecast; undefined hides the layer
  hour: number // slider position, hours after heatmap.start_at
  showTruck: boolean
}

type HoverInfo = { checkpoint: Checkpoint; routeName: string }

const HEAT_OPACITY = 0.42
// MapLibre's 512 px tiles: metres per pixel at zoom 0 on the equator.
const M_PER_PX_Z0 = 78271.517

export default function MapView({
  plan,
  selectedId,
  hoveredId,
  onSelect,
  onHoverRoute,
  heatmap,
  hour,
  showTruck,
}: Props) {
  const mapRef = useRef<MapRef>(null)
  const [hoverCp, setHoverCp] = useState<HoverInfo | null>(null)
  const [hoverHeat, setHoverHeat] = useState<number | null>(null) // heatmap point index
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

  // One feature per grid point with its level for every hour as h0..h48. The slider only
  // swaps which property the paint reads, so scrubbing never re-uploads data.
  const heatGeo = useMemo<FeatureCollection<Point>>(
    () => ({
      type: 'FeatureCollection',
      features: (heatmap?.points ?? []).map((pt, i) => ({
        type: 'Feature',
        properties: Object.fromEntries([['i', i], ...heatmap!.levels[i].map((l, h) => [`h${h}`, l])]),
        geometry: { type: 'Point', coordinates: pt },
      })),
    }),
    [heatmap],
  )

  // Circle radius that makes neighbouring grid cells just overlap, at every zoom.
  const heatRadius = useMemo(() => {
    if (!heatmap?.points.length) return 0
    const lats = heatmap.points.map((p) => p[1])
    const midLat = (Math.min(...lats) + Math.max(...lats)) / 2
    return (heatmap.spacing_mi * 1609.34 * 0.9) / (M_PER_PX_Z0 * Math.cos((midLat * Math.PI) / 180))
  }, [heatmap])

  const hourKey = `h${hour}`
  const heatColor = useMemo(
    () =>
      [
        'match',
        ['get', hourKey],
        ...RISK_LEVELS.flatMap((l, i) => [i, RISK_COLOR[l]]),
        'rgba(0,0,0,0)',
      ] as unknown as ExpressionSpecification,
    [hourKey],
  )

  const sliderTime = plan && heatmap ? Date.parse(heatmap.start_at) + hour * HOUR_MS : null
  // Hidden while parked at either end: the Start/End pins already mark those spots.
  const truckMile = selected && sliderTime !== null && showTruck ? mileAt(selected, sliderTime) : null
  const truck =
    selected && truckMile !== null && truckMile > 0.5 && truckMile < selected.distance_mi - 0.5
      ? truckPosition(selected, sliderTime!)
      : null

  // One label per route at the point halfway along it (by distance).
  const labelsGeo = useMemo<FeatureCollection<Point>>(
    () => ({
      type: 'FeatureCollection',
      features: (plan?.routes ?? []).map((r) => ({
        type: 'Feature',
        properties: { id: r.id, name: r.name },
        geometry: { type: 'Point', coordinates: pointAlong(r.geometry, 0.5) },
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
      const heatFeature = e.features?.find((f) => f.layer.id === 'heat')
      if (cpFeature && selected) {
        setHoverCp({ checkpoint: selected.checkpoints[cpFeature.properties.i], routeName: selected.name })
      } else {
        setHoverCp(null)
      }
      setHoverHeat(!cpFeature && !routeFeature && heatFeature ? (heatFeature.properties.i as number) : null)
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
      interactiveLayerIds={plan ? ['checkpoints', 'routes-hit', ...(heatmap ? ['heat'] : [])] : []}
      onMouseMove={onMouseMove}
      onMouseLeave={() => {
        setHoverCp(null)
        setHoverHeat(null)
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

      {/* Area forecast at the slider hour, under the routes. */}
      <Source id="heat" type="geojson" data={heatGeo}>
        <Layer
          id="heat"
          type="circle"
          paint={{
            'circle-color': heatColor,
            'circle-opacity': ['case', ['<', ['get', hourKey], 0], 0, HEAT_OPACITY],
            'circle-radius': ['interpolate', ['exponential', 2], ['zoom'], 0, heatRadius, 22, heatRadius * 2 ** 22],
            'circle-blur': 0.55,
          }}
        />
      </Source>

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

      {truck && (
        <Marker longitude={truck[0]} latitude={truck[1]}>
          <TruckPin />
        </Marker>
      )}

      {hoverHeat !== null && heatmap && sliderTime !== null && !hoverCp && (
        <Popup
          longitude={heatmap.points[hoverHeat][0]}
          latitude={heatmap.points[hoverHeat][1]}
          closeButton={false}
          closeOnClick={false}
          offset={8}
          maxWidth="240px"
        >
          <HeatPopup heatmap={heatmap} i={hoverHeat} hour={hour} time={sliderTime} />
        </Popup>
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
        <div className="absolute bottom-6 left-3 hidden lg:block">
          <Legend />
        </div>
      )}
    </Map>
  )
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

function TruckPin() {
  return (
    <div
      className="flex h-7 w-7 items-center justify-center rounded-full bg-slate-900 text-white shadow-lg ring-2 ring-white"
      title="Truck position at the slider time"
    >
      <svg viewBox="0 0 24 24" className="h-4 w-4" fill="currentColor" aria-hidden>
        <path d="M3 6a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v2h3.4a1 1 0 0 1 .8.4l2.6 3.5a1 1 0 0 1 .2.6V16a1 1 0 0 1-1 1h-1.1a2.5 2.5 0 0 1-4.8 0H9.9a2.5 2.5 0 0 1-4.8 0H4a1 1 0 0 1-1-1V6Zm12 4v3h4.6l-2.2-3H15Z" />
      </svg>
    </div>
  )
}

function HeatPopup({ heatmap, i, hour, time }: { heatmap: HeatmapResponse; i: number; hour: number; time: number }) {
  const level = RISK_LEVELS[heatmap.levels[i][hour]]
  if (!level) return <div className="text-xs text-slate-500">No forecast for this hour.</div>
  return (
    <div className="text-xs text-slate-700">
      <div className="mb-0.5 flex items-center gap-1.5">
        <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: RISK_COLOR[level] }} />
        <span className="font-semibold text-slate-900">{RISK_LABEL[level]}</span>
        <span className="text-slate-500">· area, {formatEta(new Date(time).toISOString())}</span>
      </div>
      <div className="tabular-nums text-slate-500">
        Wind {heatmap.wind_mph[i][hour]} mph · gusts {heatmap.gust_mph[i][hour]} mph
        <br />
        Rain {heatmap.rain_in_hr[i][hour].toFixed(2)} in/hr · snow {heatmap.snow_in_hr[i][hour].toFixed(2)} in/hr
      </div>
    </div>
  )
}
