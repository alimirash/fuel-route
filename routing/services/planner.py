"""Orchestrates: routes -> candidate stations -> optimize each -> pick the best."""

import statistics
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

from .gazetteer import resolve
from .optimizer import Costs, NoFeasiblePlan, Vehicle, optimize
from .geo import simplify
from .providers import MapboxProvider, RoutingProvider
from .stations import candidates_along, load_stations, resample

CENT = Decimal("0.01")


def plan_trip(start, finish, initial_fuel, weights, provider: RoutingProvider | None = None):
    vehicle = Vehicle()
    routes = (provider or MapboxProvider()).routes(resolve(start), resolve(finish))

    # Fixed references (primary route) make routes comparable and the score additive.
    primary = routes[0]
    median_price = statistics.median(r["price"] for r in load_stations()[0])
    ref_miles = max(primary.distance_miles, 1)
    ref_minutes = max(primary.duration_minutes, 1)
    ref_cost = ref_miles / vehicle.mpg * median_price
    minutes_per_mile = 60 / settings.DETOUR_SPEED_MPH
    costs = Costs(
        # The tiny floor avoids pointless purchases when the cost weight is zero.
        per_dollar=max(weights["cost"], 1e-6) / ref_cost,
        per_mile=weights["distance"] / ref_miles + weights["time"] * minutes_per_mile / ref_minutes,
        per_stop=weights["time"] * settings.STOP_MINUTES / ref_minutes + 1e-9,
    )

    best = None
    for number, route in enumerate(routes):
        points = resample(route)
        candidates = candidates_along(points)
        try:
            plan = optimize(candidates, route.distance_miles, float(initial_fuel), costs, vehicle)
        except NoFeasiblePlan:
            continue
        score = (plan.score + weights["distance"] * route.distance_miles / ref_miles
                 + weights["time"] * route.duration_minutes / ref_minutes)
        if best is None or score < best[0]:
            best = (score, number, route, candidates, plan)
    if best is None:
        raise NoFeasiblePlan("No route can be driven with the available fuel stations.")
    return build_response(best, len(routes), vehicle, start, finish, initial_fuel)


def build_response(best, routes_evaluated, vehicle, start, finish, initial_fuel):
    score, number, route, candidates, plan = best
    stops, total_cost, total_gallons, detour = [], Decimal(0), 0, 0.0
    fuel, mile, off = float(initial_fuel), 0.0, 0.0  # tank state at the previous stop
    for stop in plan.stops:
        c = candidates[stop.index]
        arrival = max(fuel - (c.position - mile + off + c.off_route) / vehicle.mpg, 0)
        fuel, mile, off = arrival + stop.gallons, c.position, c.off_route
        price = Decimal(str(c.price))
        cost = (price * stop.gallons).quantize(CENT, ROUND_HALF_UP)
        total_cost += cost
        total_gallons += stop.gallons
        detour += 2 * c.off_route
        stops.append({
            **{k: c.station[k] for k in ("id", "name", "address", "city", "state", "lat", "lon")},
            "mile_marker": round(c.position, 1),
            "off_route_miles": round(c.off_route, 1),
            "price_per_gallon": str(price.quantize(Decimal("0.001"))),
            "arrival_gallons": round(arrival, 1),
            "gallons": stop.gallons,
            "cost": str(cost),
        })

    distance = route.distance_miles + detour
    minutes = (route.duration_minutes + detour * 60 / settings.DETOUR_SPEED_MPH
               + len(stops) * settings.STOP_MINUTES)
    return {
        "start": start,
        "finish": finish,
        "initial_fuel_gallons": str(initial_fuel),
        "total_fuel_cost": str(total_cost.quantize(CENT)),
        "total_gallons_purchased": total_gallons,
        "fuel_consumed_gallons": round(distance / vehicle.mpg, 2),
        "total_distance_miles": round(distance, 1),
        "detour_miles": round(detour, 1),
        "estimated_duration_minutes": round(minutes),
        "fuel_stops": stops,
        "optimization": {
            "score": round(score, 4),
            "selected_route_index": number,
            "routes_evaluated": routes_evaluated,
        },
        "route": {
            "type": "LineString",
            "coordinates": simplify(route.coordinates),
        },
    }
