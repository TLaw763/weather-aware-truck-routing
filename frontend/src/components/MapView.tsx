import Map, { NavigationControl } from 'react-map-gl/maplibre'

// Free vector tiles, no key needed.
const MAP_STYLE = 'https://tiles.openfreemap.org/styles/liberty'

// Continental US view.
const INITIAL_VIEW = { longitude: -98.5, latitude: 39.5, zoom: 3.6 }

export default function MapView() {
  return (
    <Map initialViewState={INITIAL_VIEW} mapStyle={MAP_STYLE} style={{ position: 'absolute', inset: 0 }}>
      <NavigationControl position="top-right" />
      {/* Route lines, checkpoints and the heatmap layer are added in milestones 4–5 */}
    </Map>
  )
}
