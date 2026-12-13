from dataclasses import dataclass
from typing import Protocol

import requests
from django.conf import settings
from django.core.cache import cache

METERS_PER_MILE = 1609.344


class RoutingError(RuntimeError):
    pass


@dataclass(frozen=True)
class Route:
    distance_miles: float
    duration_minutes: float
    coordinates: list  # [[lon, lat], ...]


class RoutingProvider(Protocol):
    def routes(self, start: tuple, finish: tuple) -> list[Route]: ...


class MapboxProvider:
    URL = "https://api.mapbox.com/directions/v5/mapbox/driving/{}"
    session = requests.Session()

    def routes(self, start, finish):
        points = f"{start[1]:.5f},{start[0]:.5f};{finish[1]:.5f},{finish[0]:.5f}"
        key = f"routes:{points}"
        if (cached := cache.get(key)) is not None:
            return cached
        if not settings.MAPBOX_TOKEN:
            raise RoutingError("MAPBOX_TOKEN is not configured.")
        try:
            response = self.session.get(
                self.URL.format(points),
                params={
                    "alternatives": "true",
                    "geometries": "geojson",
                    "overview": "full",
                    "access_token": settings.MAPBOX_TOKEN,
                },
                timeout=10,
            )
            response.raise_for_status()
            body = response.json()
        except (requests.RequestException, ValueError) as exc:
            # The exception text holds the URL, including the token: do not echo it.
            raise RoutingError("Routing provider request failed.") from exc
        if body.get("code") != "Ok":
            raise RoutingError(f"No route found ({body.get('code')}).")
        routes = [
            Route(r["distance"] / METERS_PER_MILE, r["duration"] / 60, r["geometry"]["coordinates"])
            for r in body["routes"]
        ]
        cache.set(key, routes)
        return routes
