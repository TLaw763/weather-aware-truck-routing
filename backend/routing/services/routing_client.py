"""Routing and geocoding providers.

OpenRouteService (HeiGIT) `driving-hgv` is the main provider: real truck routing with a
weight restriction. Its public API only returns alternative routes for trips under 100 km, so
longer trips get alternatives by routing through via-points pushed sideways from the midpoint.
Mapbox Directions (car profile) is a fallback for when ORS is down or rejects the key.
"""

import logging
import math
import re
from collections import defaultdict
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field, replace

import requests

from .geometry import backtrack_ratio, overlap, sample_every
from .sampling import LngLat, Step, cumulative_distances, haversine_mi

log = logging.getLogger(__name__)

ORS_DIRECTIONS_URL = "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson"
ORS_GEOCODE_URL = "https://api.heigit.org/pelias/v1/autocomplete"
MAPBOX_DIRECTIONS_URL = "https://api.mapbox.com/directions/v5/mapbox/driving/{coords}"
MAPBOX_GEOCODE_URL = "https://api.mapbox.com/search/geocode/v6/forward"
TIMEOUT_S = 30

LBS_PER_TONNE = 2204.62
# Tractor + empty trailer. The user enters the load; ORS wants gross vehicle weight.
TARE_WEIGHT_LBS = 35_000

# Straight-line distance under which ORS native alternatives are worth trying (road < 100 km).
SHORT_TRIP_MI = 45
# Sideways offsets for via-points, as a share of the straight-line distance. Second round only
# runs if the first doesn't give enough distinct routes.
VIA_ROUNDS = ((0.15, 0.30), (0.08, 0.45))
VIA_SNAP_RADIUS_M = 25_000
ENDPOINT_SNAP_RADIUS_M = 5_000
MAX_DETOUR_FACTOR = 1.6  # drop alternatives taking more than 60% longer than the fastest
DUPLICATE_OVERLAP = 0.85
MAX_BACKTRACK = 0.01

ORS_ROUTE_NOT_FOUND = 2009
ORS_POINT_NOT_FOUND = 2010
ORS_LIMIT_EXCEEDED = 2004


class RoutingError(Exception):
    """A routing failure. user_error=True means the request itself can't be routed."""

    def __init__(self, message: str, *, user_error: bool = False):
        super().__init__(message)
        self.user_error = user_error


class _AlternativesLimit(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Route:
    coords: list[LngLat]
    distance_mi: float
    duration_s: float
    steps: list[Step]
    provider: str  # "ors" (truck profile) or "mapbox" (car profile)
    roads: list[str] = field(default_factory=list)  # main roads, longest first
    via: LngLat | None = None


@dataclass(frozen=True, slots=True)
class Place:
    label: str
    lng: float
    lat: float


def gross_weight_tonnes(load_lbs: float) -> float:
    return round((TARE_WEIGHT_LBS + load_lbs) / LBS_PER_TONNE, 1)


def via_candidates(a: LngLat, b: LngLat, fractions: tuple[float, ...]) -> list[LngLat]:
    """Points either side of the midpoint, offset perpendicular to the straight line."""
    mid_lat = (a[1] + b[1]) / 2
    kx = math.cos(math.radians(mid_lat))  # degrees of longitude are shorter away from the equator
    ax, ay, bx, by = a[0] * kx, a[1], b[0] * kx, b[1]
    mx, my = (ax + bx) / 2, (ay + by) / 2
    px, py = -(by - ay), bx - ax  # perpendicular, same length as the straight line
    points = []
    for f in fractions:
        for side in (1, -1):
            points.append(((mx + side * f * px) / kx, my + side * f * py))
    return points


# Interstates, US highways and state routes ("I 35E", "US 287", "KS 96"); not county roads.
_HIGHWAY_REF = re.compile(r"^(I|US|(?!CR\b)[A-Z]{2})[ -]?\d+[A-Z]?$")


def _top_roads(distance_by_name: dict[str, float], limit: int = 3) -> list[str]:
    """Main roads by distance. Step names can hold several, e.g. "S Dumas Ave, US 87, US 287"."""
    by_part: dict[str, float] = defaultdict(float)
    for name, dist in distance_by_name.items():
        for part in (p.strip() for p in name.split(",")):
            if part and part != "-":
                by_part[part] += dist
    highways = {n: d for n, d in by_part.items() if _HIGHWAY_REF.match(n)}
    pool = highways or by_part
    return [n for n, _ in sorted(pool.items(), key=lambda kv: -kv[1])[:limit]]


def parse_ors(data: dict) -> list[Route]:
    routes = []
    for feature in data.get("features", []):
        props = feature["properties"]
        coords = [(c[0], c[1]) for c in feature["geometry"]["coordinates"]]
        steps, by_name = [], defaultdict(float)
        for seg in props.get("segments", []):
            for s in seg.get("steps", []):
                steps.append(Step(s["way_points"][0], s["way_points"][1], s.get("duration", 0.0)))
                by_name[s.get("name", "")] += s.get("distance", 0.0)
        summary = props.get("summary", {})
        duration = summary.get("duration", 0.0)
        if not steps:
            steps = [Step(0, len(coords) - 1, duration)]
        routes.append(
            Route(coords, summary.get("distance", 0.0), duration, steps, "ors", _top_roads(by_name))
        )
    return routes


def parse_mapbox(data: dict) -> list[Route]:
    routes = []
    for r in data.get("routes", []):
        coords = [(c[0], c[1]) for c in r["geometry"]["coordinates"]]
        steps, offset = [], 0
        for leg in r.get("legs", []):
            durations = leg.get("annotation", {}).get("duration", [])
            steps += [Step(offset + i, offset + i + 1, d) for i, d in enumerate(durations)]
            offset += len(durations)
        if not steps:
            steps = [Step(0, len(coords) - 1, r["duration"])]
        roads = [s.strip() for leg in r.get("legs", []) for s in leg.get("summary", "").split(",")]
        routes.append(
            Route(
                coords,
                r["distance"] / 1609.344,
                r["duration"],
                steps,
                "mapbox",
                [x for x in roads if x][:3],
            )
        )
    return routes


class RoutingClient:
    def __init__(self, ors_key: str, mapbox_token: str = ""):
        self.ors_key = ors_key
        self.mapbox_token = mapbox_token

    # --- geocoding -------------------------------------------------------------------------

    def geocode(self, text: str, limit: int = 5) -> list[Place]:
        try:
            return self._ors_geocode(text, limit)
        except RoutingError:
            if not self.mapbox_token:
                raise
            log.warning("ORS geocoding failed; falling back to Mapbox")
            return self._mapbox_geocode(text, limit)

    def _ors_geocode(self, text: str, limit: int) -> list[Place]:
        params = {"api_key": self.ors_key, "text": text, "size": limit, "boundary.country": "US"}
        data = self._get_json(ORS_GEOCODE_URL, params, "Geocoding service")
        return [
            Place(f["properties"]["label"], *f["geometry"]["coordinates"][:2])
            for f in data.get("features", [])
        ]

    def _mapbox_geocode(self, text: str, limit: int) -> list[Place]:
        params = {"access_token": self.mapbox_token, "q": text, "country": "us", "limit": limit}
        data = self._get_json(MAPBOX_GEOCODE_URL, params, "Geocoding service")
        return [
            Place(f["properties"]["full_address"], *f["geometry"]["coordinates"][:2])
            for f in data.get("features", [])
        ]

    # --- routing ---------------------------------------------------------------------------

    def route_options(
        self, origin: LngLat, destination: LngLat, load_lbs: float, want: int = 3
    ) -> list[Route]:
        """Up to `want` distinct truck routes, fastest first."""
        try:
            return self._ors_options(origin, destination, load_lbs, want)
        except RoutingError as exc:
            if exc.user_error or not self.mapbox_token:
                raise
            log.warning("ORS routing failed (%s); falling back to Mapbox", exc)
            routes = self._mapbox_routes(origin, destination)
            if not routes:
                raise
            return routes[:want]

    def _ors_options(
        self, origin: LngLat, destination: LngLat, load_lbs: float, want: int
    ) -> list[Route]:
        if haversine_mi(origin, destination) < SHORT_TRIP_MI:
            try:
                routes = self._ors_directions([origin, destination], load_lbs, alternatives=True)
                if len(routes) >= want:
                    return routes[:want]
            except _AlternativesLimit:
                pass

        with ThreadPoolExecutor(max_workers=5) as pool:
            primary_future = pool.submit(self._ors_directions, [origin, destination], load_lbs)
            pending = self._submit_vias(pool, origin, destination, load_lbs, VIA_ROUNDS[0])
            primary = primary_future.result()[0]  # failure here is a real routing failure
            detours = _collect(pending)
            chosen = self._pick_distinct(primary, detours, want)
            if len(chosen) < want:
                pending = self._submit_vias(pool, origin, destination, load_lbs, VIA_ROUNDS[1])
                chosen = self._pick_distinct(primary, detours + _collect(pending), want)
        return chosen

    def _submit_vias(
        self, pool: ThreadPoolExecutor, origin: LngLat, destination: LngLat, load_lbs: float,
        fractions: tuple[float, ...],
    ) -> list[tuple[LngLat, Future]]:  # fmt: skip
        radiuses = [ENDPOINT_SNAP_RADIUS_M, VIA_SNAP_RADIUS_M, ENDPOINT_SNAP_RADIUS_M]
        return [
            (
                v,
                pool.submit(
                    self._ors_directions, [origin, v, destination], load_lbs, radiuses=radiuses
                ),
            )  # fmt: skip
            for v in via_candidates(origin, destination, fractions)
        ]

    @staticmethod
    def _pick_distinct(primary: Route, candidates: list[Route], want: int) -> list[Route]:
        def samples(r: Route):
            return sample_every(r.coords, cumulative_distances(r.coords))

        chosen = [primary]
        chosen_samples = [samples(primary)]
        for r in sorted(candidates, key=lambda r: r.duration_s):
            if len(chosen) >= want:
                break
            if r.duration_s > primary.duration_s * MAX_DETOUR_FACTOR:
                continue
            s = samples(r)
            if backtrack_ratio(s) > MAX_BACKTRACK:
                continue
            if any(overlap(s, c) > DUPLICATE_OVERLAP for c in chosen_samples):
                continue
            chosen.append(r)
            chosen_samples.append(s)
        return chosen

    def _ors_directions(
        self,
        coords: list[LngLat],
        load_lbs: float,
        *,
        alternatives: bool = False,
        radiuses: list[int] | None = None,
    ) -> list[Route]:
        body: dict = {
            "coordinates": [list(c) for c in coords],
            "units": "mi",
            "radiuses": radiuses or [ENDPOINT_SNAP_RADIUS_M] * len(coords),
            "options": {
                "vehicle_type": "hgv",
                "profile_params": {"restrictions": {"weight": gross_weight_tonnes(load_lbs)}},
            },
        }
        if alternatives:
            body["alternative_routes"] = {
                "target_count": 3,
                "weight_factor": 1.6,
                "share_factor": 0.6,
            }
        try:
            res = requests.post(
                ORS_DIRECTIONS_URL,
                json=body,
                headers={"Authorization": self.ors_key},
                timeout=TIMEOUT_S,
            )
        except requests.RequestException as exc:
            raise RoutingError("Routing service is unreachable.") from exc
        if res.ok:
            return parse_ors(res.json())

        code, message = _ors_error(res)
        if alternatives and code == ORS_LIMIT_EXCEEDED:
            raise _AlternativesLimit()
        if code == ORS_POINT_NOT_FOUND:
            raise RoutingError(
                "Couldn't find a road a truck can use near one of the locations.", user_error=True
            )
        if code == ORS_ROUTE_NOT_FOUND:
            raise RoutingError("No truck route was found between these locations.", user_error=True)
        raise RoutingError(f"Routing service error (HTTP {res.status_code}): {message}")

    def _mapbox_routes(self, origin: LngLat, destination: LngLat) -> list[Route]:
        coords = f"{origin[0]},{origin[1]};{destination[0]},{destination[1]}"
        params = {
            "access_token": self.mapbox_token,
            "alternatives": "true",
            "geometries": "geojson",
            "overview": "full",
            "annotations": "duration",
        }
        data = self._get_json(
            MAPBOX_DIRECTIONS_URL.format(coords=coords), params, "Routing service"
        )
        return parse_mapbox(data)

    @staticmethod
    def _get_json(url: str, params: dict, service: str) -> dict:
        try:
            res = requests.get(url, params=params, timeout=TIMEOUT_S)
        except requests.RequestException as exc:
            # Don't include the exception text: it can contain the URL with the API key.
            raise RoutingError(f"{service} is unreachable.") from exc
        if not res.ok:
            raise RoutingError(f"{service} error (HTTP {res.status_code}).")
        return res.json()


def _collect(pending: list[tuple[LngLat, Future]]) -> list[Route]:
    """Detour routes that succeeded. A via-point nowhere near a road is fine to skip."""
    routes = []
    for via, future in pending:
        try:
            routes.append(replace(future.result()[0], via=via))
        except (RoutingError, _AlternativesLimit, IndexError):
            continue
    return routes


def _ors_error(res: requests.Response) -> tuple[int | None, str]:
    try:
        err = res.json().get("error", {})
    except ValueError:
        return None, res.reason or ""
    if isinstance(err, dict):
        return err.get("code"), str(err.get("message", ""))[:200]
    return None, str(err)[:200]
