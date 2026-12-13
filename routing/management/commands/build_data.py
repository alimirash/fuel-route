"""One-off preprocessing: geocode fuel stations offline (city + state)."""

import csv
import re

import geonamescache
import zipcodes
from django.conf import settings
from django.core.management.base import BaseCommand

from routing.services.gazetteer import US_STATES, normalize_city


def place_index():
    """Returns coordinates, display names and populations keyed by (city, state)."""
    points: dict[tuple[str, str], list] = {}
    labels, population = {}, {}
    for z in zipcodes.list_all():
        if z["state"] not in US_STATES or not z["lat"]:
            continue
        for name in [z["city"], *z.get("acceptable_cities", [])]:
            key = (normalize_city(name), z["state"])
            labels.setdefault(key, name)
            points.setdefault(key, []).append((float(z["lat"]), float(z["long"])))
    index = {
        key: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v))
        for key, v in points.items()
    }
    # GeoNames fills small towns that have no ZIP code of their own.
    cities = geonamescache.GeonamesCache(min_city_population=500).get_cities().values()
    for c in sorted(cities, key=lambda c: -c["population"]):
        if c["countrycode"] == "US":
            key = (normalize_city(c["name"]), c["admin1code"])
            index.setdefault(key, (c["latitude"], c["longitude"]))
            labels.setdefault(key, c["name"])
            population.setdefault(key, c["population"])
    return index, labels, population


class Command(BaseCommand):
    help = "Build data/places.csv and data/stations.csv"

    def handle(self, *args, **options):
        index, labels, population = place_index()
        stations: dict[str, dict] = {}
        unmatched = set()
        with open(settings.DATA_DIR / "fuel-prices.csv", newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                state = row["State"].strip()
                if state not in US_STATES:
                    continue
                city = row["City"].strip()
                point = index.get((normalize_city(city), state))
                station_id = row["OPIS Truckstop ID"]
                if point is None:
                    unmatched.add((city, state))
                    continue
                price = float(row["Retail Price"])
                # Duplicate IDs: keep the lowest listed price.
                if station_id not in stations or price < stations[station_id]["price"]:
                    stations[station_id] = {
                        "id": station_id,
                        "name": re.sub(r"\s+", " ", row["Truckstop Name"]).strip(),
                        "address": row["Address"].strip(),
                        "city": city,
                        "state": state,
                        "price": price,
                        "lat": round(point[0], 5),
                        "lon": round(point[1], 5),
                    }

        with open(settings.DATA_DIR / "stations.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(next(iter(stations.values()))))
            writer.writeheader()
            writer.writerows(stations.values())
        with open(settings.DATA_DIR / "places.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["city", "state", "lat", "lon", "name", "population"])
            for (city, state), (lat, lon) in sorted(index.items()):
                writer.writerow([city, state, round(lat, 5), round(lon, 5),
                                 labels[(city, state)], population.get((city, state), 0)])

        self.stdout.write(f"stations={len(stations)} unmatched_cities={len(unmatched)}")
        self.stdout.write(str(sorted(unmatched)[:40]))
