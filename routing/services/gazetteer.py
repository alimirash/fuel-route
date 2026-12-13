"""Offline US location lookup, so routing is the only external call."""

import csv
import re
from functools import lru_cache
from itertools import islice

import numpy as np
from django.conf import settings

from .geo import haversine

US_STATES = frozenset(
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE "
    "NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()
)
# Driving trips only: these have no road link to the contiguous US.
MAX_MILES_FROM_PLACE = 75


class UnknownLocation(ValueError):
    pass


def normalize_city(name: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", " ", name.lower().replace("'", "")).split()
    aliases = {"saint": "st", "fort": "ft", "mount": "mt"}
    return "".join(aliases.get(w, w) for w in words)


@lru_cache(maxsize=1)
def load_places():
    with open(settings.DATA_DIR / "places.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    points = {}
    for row in rows:
        lat, lon = float(row["lat"]), float(row["lon"])
        if lat == 0.0 and lon == 0.0:  # overseas/military sentinels
            continue
        points.setdefault((row["city"], row["state"]), (row["name"], lat, lon))
    index = {key: (lat, lon) for key, (_, lat, lon) in points.items()}
    coords = [(lat, lon) for _, lat, lon in points.values()]
    labels = [f"{name}, {key[1]}" for key, (name, _, _) in points.items()]
    # Largest places first, for suggestions.
    ranked = sorted(rows, key=lambda r: -int(r["population"]))
    names = [(r["city"], f"{r['name']}, {r['state']}") for r in ranked]
    return index, np.array(coords), names, labels


def suggest(query: str, limit: int = 8) -> list[str]:
    city, _, state = query.partition(",")
    prefix, state = normalize_city(city), state.strip().upper()
    if len(prefix) < 2:
        return []
    matches = (label for key, label in load_places()[2]
               if key.startswith(prefix) and label.rsplit(", ", 1)[1].startswith(state))
    return list(islice(matches, limit))


def nearest(lat: float, lon: float) -> dict:
    """A human label for a point, or UnknownLocation when it is outside the USA."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise UnknownLocation("Those coordinates are not valid.")
    _, coords, _, labels = load_places()
    distances = haversine(lat, lon, coords[:, 0], coords[:, 1])
    closest = int(np.argmin(distances))
    miles = float(distances[closest])
    if miles > MAX_MILES_FROM_PLACE:
        raise UnknownLocation("Those coordinates are outside the USA.")
    return {
        "label": f"Near {labels[closest]}",
        "lat": lat,
        "lon": lon,
        "miles": round(miles, 1),
    }


def resolve(text: str) -> tuple[float, float]:
    """Accepts 'City, ST' or 'lat,lon' and returns (lat, lon)."""
    index, coords, _, _ = load_places()
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 2:
        raise UnknownLocation(f"'{text}': use 'City, ST' or 'lat,lon'.")
    try:
        lat, lon = float(parts[0]), float(parts[1])
    except ValueError:
        point = index.get((normalize_city(parts[0]), parts[1].upper()))
        if point is None:
            raise UnknownLocation(f"'{text}' is not a known US city.") from None
        return point
    if not haversine(lat, lon, coords[:, 0], coords[:, 1]).min() <= MAX_MILES_FROM_PLACE:
        raise UnknownLocation(f"'{text}' is not within the USA.")
    return lat, lon
