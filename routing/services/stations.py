"""Station dataset (loaded once) and matching stations to a route."""

import csv
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from django.conf import settings

from .geo import haversine
from .providers import Route


@dataclass(frozen=True)
class Candidate:
    station: dict
    position: float   # miles from start, along the route
    off_route: float  # estimated one-way road miles from the route
    price: float


@lru_cache(maxsize=1)
def load_stations():
    with open(settings.DATA_DIR / "stations.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r.update(price=float(r["price"]), lat=float(r["lat"]), lon=float(r["lon"]))
    return rows, np.array([r["lat"] for r in rows]), np.array([r["lon"] for r in rows])


def resample(route: Route, step: float = 1.0):
    """Evenly spaced points (lat, lon, mile) along the route."""
    lon, lat = np.array(route.coordinates, dtype=float).T
    miles = np.concatenate(([0], np.cumsum(haversine(lat[:-1], lon[:-1], lat[1:], lon[1:]))))
    marks = np.append(np.arange(0, miles[-1], step), miles[-1])
    scale = route.distance_miles / miles[-1] if miles[-1] else 1
    return np.interp(marks, miles, lat), np.interp(marks, miles, lon), marks * scale


def candidates_along(points) -> list[Candidate]:
    rows, s_lat, s_lon = load_stations()
    lat, lon, mile = points
    pad = settings.STATION_RADIUS_MILES / 40  # degrees, generous
    near = np.flatnonzero(
        (s_lat > lat.min() - pad) & (s_lat < lat.max() + pad)
        & (s_lon > lon.min() - pad) & (s_lon < lon.max() + pad)
    )
    found = []
    for chunk in np.array_split(near, max(1, len(near) // 256)):
        dist = haversine(s_lat[chunk, None], s_lon[chunk, None], lat[None, :], lon[None, :])
        closest = dist.argmin(axis=1)
        for row, k, d in zip(chunk, closest, dist[np.arange(len(chunk)), closest]):
            if d <= settings.STATION_RADIUS_MILES:
                found.append(Candidate(
                    rows[row], float(mile[k]), float(d) * settings.ROAD_FACTOR, rows[row]["price"]
                ))
    return prune(found)


def prune(found: list[Candidate], bin_miles: int = 25, keep: int = 4) -> list[Candidate]:
    """Keep the best few stations per stretch of road to bound the search."""
    bins: dict[int, list] = {}
    for c in found:
        bins.setdefault(int(c.position // bin_miles), []).append(c)
    kept = [
        c
        for group in bins.values()
        for c in sorted(group, key=lambda c: c.price + 0.02 * c.off_route)[:keep]
    ]
    return sorted(kept, key=lambda c: c.position)
