import itertools
import random
from dataclasses import dataclass

import pytest

from routing.services.optimizer import Costs, NoFeasiblePlan, Vehicle, optimize


@dataclass
class S:
    position: float
    price: float
    off_route: float = 0.0


CHEAPEST = Costs(per_dollar=1, per_mile=0, per_stop=0)


def test_no_stop_when_initial_fuel_is_enough():
    assert optimize([S(100, 3.0)], 400, 50, CHEAPEST).stops == []


def test_buys_only_enough_to_reach_cheaper_station():
    plan = optimize([S(400, 4.0), S(600, 3.0)], 900, 50, CHEAPEST)
    assert [(s.index, s.gallons) for s in plan.stops] == [(0, 10), (1, 30)]


def test_gap_beyond_range_is_infeasible():
    with pytest.raises(NoFeasiblePlan):
        optimize([S(100, 3.0)], 900, 50, CHEAPEST)


def test_matches_brute_force():
    vehicle = Vehicle(tank=6, mpg=10)
    rng = random.Random(1)
    for _ in range(200):
        stations = [S(p, rng.choice([2, 3, 4, 5])) for p in sorted(rng.sample(range(10, 150, 10), 3))]
        best = None
        for buys in itertools.product(range(7), repeat=3):
            fuel, at, cost = 6.0, 0, 0
            for station, gallons in zip(stations, buys):
                if gallons:
                    fuel -= (station.position - at) / 10
                    if fuel < 0 or fuel + gallons > 6:
                        break
                    fuel, at, cost = fuel + gallons, station.position, cost + gallons * station.price
            else:
                if fuel >= (160 - at) / 10 and (best is None or cost < best):
                    best = cost
        if best is None:
            with pytest.raises(NoFeasiblePlan):
                optimize(stations, 160, 6, CHEAPEST, vehicle)
        else:
            assert optimize(stations, 160, 6, CHEAPEST, vehicle).score == pytest.approx(best)
