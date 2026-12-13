"""Dynamic programming over (station, fuel level) with 1-gallon purchases.

Pure logic: no Django, no I/O. Labels are bucketed by whole gallons while the exact
fractional fuel is kept, so feasibility is exact and optimality is within about 1 gallon.
"""

from dataclasses import dataclass

import numpy as np

EPS = 1e-9


class NoFeasiblePlan(RuntimeError):
    pass


@dataclass(frozen=True)
class Vehicle:
    tank: float = 50.0
    mpg: float = 10.0


@dataclass(frozen=True)
class Costs:
    """Score units added per gallon-dollar, detour mile and fuel stop."""
    per_dollar: float
    per_mile: float
    per_stop: float


@dataclass(frozen=True)
class Stop:
    index: int
    gallons: int


@dataclass(frozen=True)
class Plan:
    score: float
    stops: list[Stop]


def optimize(stations, distance, initial_fuel, costs: Costs, vehicle=Vehicle()) -> Plan:
    """`stations` must be sorted by position and expose position, off_route, price."""
    if initial_fuel * vehicle.mpg + EPS >= distance:
        return Plan(0.0, [])

    n, levels = len(stations), int(vehicle.tank) + 1
    position = np.array([s.position for s in stations], dtype=float)
    off = np.array([s.off_route for s in stations], dtype=float)
    # Arrival labels per station and whole-gallon bucket.
    score = np.full((n, levels), np.inf)
    fuel = np.zeros((n, levels))
    parent = np.zeros((n, levels, 3), dtype=int)  # previous station, bucket, gallons

    start_fuel = initial_fuel - (position + off) / vehicle.mpg
    for j in np.flatnonzero(start_fuel >= -EPS):
        b = int(start_fuel[j] + EPS)
        score[j, b], fuel[j, b], parent[j, b] = 0.0, max(start_fuel[j], 0), (-1, 0, 0)

    best_score, best_last = np.inf, None
    buy = np.arange(1, levels)
    for i, station in enumerate(stations):
        src = np.flatnonzero(np.isfinite(score[i]))
        if not src.size:
            continue
        # Every (arrival label, gallons bought) pair that fits in the tank.
        after = fuel[i, src, None] + buy
        value = (score[i, src, None] + buy * station.price * costs.per_dollar
                 + 2 * station.off_route * costs.per_mile + costs.per_stop)
        rows, cols = np.nonzero(after <= vehicle.tank + EPS)
        after, value = after[rows, cols], value[rows, cols]
        # Worst first, so the best write wins for duplicate buckets.
        order = np.argsort(-value, kind="stable")
        after, value = after[order], value[order]
        origin, gallons = src[rows[order]], buy[cols[order]]
        dep = np.full(levels, -1)
        dep[(after + EPS).astype(int)] = np.arange(after.size)
        dep = dep[dep >= 0]
        dep = dep[np.argsort(-value[dep], kind="stable")]

        to_end = (distance - station.position + station.off_route) / vehicle.mpg
        for k in dep[after[dep] + EPS >= to_end]:
            if value[k] < best_score:
                best_score, best_last = float(value[k]), (i, origin[k], gallons[k])

        reach = vehicle.tank * vehicle.mpg
        for j in range(i + 1, n):
            gap = position[j] - station.position
            if gap > reach:
                break
            left = after[dep] - (gap + station.off_route + off[j]) / vehicle.mpg
            ok = left >= -EPS
            ks, left = dep[ok], np.maximum(left[ok], 0)
            b = (left + EPS).astype(int)
            better = value[ks] < score[j, b]
            ks, left, b = ks[better], left[better], b[better]
            score[j, b], fuel[j, b] = value[ks], left
            parent[j, b] = np.column_stack((np.full(ks.size, i), origin[ks], gallons[ks]))

    if best_last is None:
        raise NoFeasiblePlan("Cannot reach a fuel station with the available fuel, or a gap exceeds the range.")
    stops = []
    i, bucket, gallons = best_last
    while i >= 0:
        stops.append(Stop(int(i), int(gallons)))
        i, bucket, gallons = parent[i, bucket]
    return Plan(best_score, stops[::-1])
