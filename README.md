# Fuel-Efficient Route Planner

Plans a US road trip: which route to take, where to refuel and how many gallons to buy, balancing **fuel cost, distance and driving time**. Django REST API with a web UI.

Vehicle model: 50-gallon tank, 10 mpg (500-mile range).

![Desktop: route, fuel stops and trip summary](docs/screenshots/desktop.png)

## The problem

Given a route of length `L` and stations along it, each with a price, choose where to stop and how much to buy so that the tank never runs empty or overflows, and the trip scores as low as possible.

This is a variant of the **gas station problem**. Khuller, Malekian and Mestre, [*To Fill or Not to Fill*](https://www.cs.umd.edu/projects/gas/gas-station.pdf), solve the fixed-path, money-only case exactly. This project also has to price **detours and stop time**, so it uses a more general dynamic program.

## Pipeline

1. Fetch the route and its alternatives with **one** Mapbox Directions call.
2. Keep stations within 10 miles of each route, then the best 4 per 25 miles.
3. Run the optimizer on each route.
4. Return the route and plan with the lowest score.

## The model

| Symbol | Meaning |
|---|---|
| `x_i` | Position of station `i` along the route (miles) |
| `o_i` | Estimated one-way detour to station `i` (miles) |
| `p_i` | Price at station `i` (USD per gallon) |
| `q_i` | Gallons bought at station `i` (integer) |
| `f_0` | Fuel in the tank at the start (gallons) |
| `k` | Number of stops |
| `w_c, w_d, w_t` | Weights for cost, distance and time (sum to 1) |

### Objective

```math
\text{score} = w_c \frac{C}{C_{ref}} + w_d \frac{D}{D_{ref}} + w_t \frac{T}{T_{ref}}
```

```math
C = \sum_{stops} q_i \, p_i \qquad
D = L + \sum_{stops} 2 o_i \qquad
T = T_{route} + \sum_{stops} \left( \frac{2 o_i}{40} \cdot 60 + 10 \right)
```

Time is in minutes: detours are driven at 40 mph and each stop adds 10 minutes.

Dollars, miles and minutes cannot be added directly, so each is divided by a reference: `D_ref` and `T_ref` are the distance and duration of the first Mapbox route, and `C_ref = D_ref / 10 × median station price`. All alternatives share the same references, so their scores are comparable.

### Constraints

```math
0 \le \text{fuel} \le 50 \qquad \text{fuel used} = \frac{\text{miles driven}}{10}
```

## The optimizer

Dynamic programming (DP) splits the trip into smaller questions and solves each once: *what is the lowest score for reaching station `j` with `g` whole gallons left?* Call it `V(j, g)`.

Because the objective is a sum, each stop has a fixed set of prices:

```math
\lambda_c = \frac{w_c}{C_{ref}} \qquad
\lambda_d = \frac{w_d}{D_{ref}} + \frac{1.5\, w_t}{T_{ref}} \qquad
\lambda_s = \frac{10\, w_t}{T_{ref}}
```

**Start.** Every station reachable on the initial fuel begins with score 0:

```math
V\left(j,\ \left\lfloor f_0 - \tfrac{x_j + o_j}{10} \right\rfloor\right) = 0
```

**Transition.** From station `i`, holding fuel `f`, buy `q ≥ 1` gallons and drive to a later station `j`:

```math
V(j, \lfloor f' \rfloor) = \min \Big[ V(i, \lfloor f \rfloor) + q\, p_i \lambda_c + 2 o_i \lambda_d + \lambda_s \Big]
```

```math
f' = f + q - \frac{(x_j - x_i) + o_i + o_j}{10} \ge 0 \qquad f + q \le 50 \qquad x_j - x_i \le 500
```

**Finish.** A purchase at station `i` completes the trip if

```math
f + q \ge \frac{L - x_i + o_i}{10}
```

The best such state is traced back through parent pointers to list the stops. The route's own distance and time terms are then added.

Details:

- Each state keeps its **exact** fractional fuel, so feasibility is never affected by rounding.
- A tiny minimum cost weight and per-stop penalty prevent pointless purchases and stops.
- **Complexity:** about `O(N · (G² + M · G))` per route, for `N` stations, `M` stations within range and `G = 50` gallon levels. NumPy vectorizes the inner loops.

## Worked example

Cost weight 1, no detours, `L = 1000` miles, starting full.

| Mile | 150 | 300 | 450 | 600 | 750 | 900 |
|---|---|---|---|---|---|---|
| USD per gallon | 3.50 | 3.20 | 3.60 | 3.00 | 3.40 | 3.10 |

| Stop | Arrive with | Buy | Why | Cost (USD) |
|---|---|---|---|---|
| Mile 300 | 20 gal | 10 gal | Just enough to reach the cheaper station at mile 600 | 32 |
| Mile 600 | 0 gal | 40 gal | Just enough to finish | 120 |

**Total: 152 USD.** The paper's fill rule gives the same plan: buy only what reaches the next *planned* stop if it is cheaper, otherwise fill up.

## Real example: New York to Las Vegas

**Cheapest** preset, full tank. 2,608 miles (38 of them detours), 42 h 58 min, 2 routes compared, the second one selected.

| # | Station | Mile | USD/gal | Arrive (gal) | Buy (gal) | Cost (USD) | Why this amount |
|---|---|---|---|---|---|---|---|
| 1 | Sheetz #774, New Concord, OH | 465 | 3.059 | 3.3 | 7 | 21.41 | Just reaches the cheaper stop 2 |
| 2 | Sheetz #770, London, OH | 559 | 2.999 | 0.3 | 40 | 119.96 | Just reaches the cheaper stop 3 |
| 3 | QuikTrip #605, Saint Louis, MO | 955 | 2.899 | 0.0 | 49 | 142.05 | Fills up at a low price |
| 4 | Rapid Roberts #122, Joplin, MO | 1,234 | 2.899 | 20.6 | 28 | 81.17 | Just reaches the cheaper stop 5 |
| 5 | QuikTrip #7914, Amarillo, TX | 1,708 | 2.846 | 0.4 | 49 | 139.44 | Cheapest on the trip, so fill up |
| 6 | Allsup #2400, San Jon, NM | 1,788 | 3.059 | 40.8 | 9 | 27.53 | Tops up before a pricier stop |
| 7 | NKS Royal Truckstop, Gallup, NM | 2,128 | 3.119 | 15.5 | 29 | 90.45 | Just enough to finish |

**Total: 211 gallons, 622.01 USD.** The starting 50 gallons are not counted.

The plan follows the paper's fill rule. Stop 6 also shows a limit of the **Cheapest** preset: it adds a stop to save well under 1 USD, because stop time has very little weight.

## Accuracy

The result is **near-optimal, not proven optimal**. Two shortcuts keep it fast:

- only one state is kept per whole gallon;
- only 4 stations are kept per 25 miles.

One-off checks, not part of the test suite:

| Check | Result |
|---|---|
| Money only, no detours, 2,000 random cases vs. an exhaustive search using the paper's fill rule | No difference |
| Real station data on synthetic routes, 12 scenarios vs. an exact solver over all stations | Score at most 0.51% worse |

Both are "optimal" only within the model: integer purchases and estimated detours.

## Assumptions and limits

- The price file has no coordinates, so stations sit at their city centre. **This is the largest source of error.**
- Detours are estimated as straight-line distance × 1.3.
- Only fuel bought on the trip is counted. With a full tank, trips under 500 miles cost 0 USD.
- Only the alternatives Mapbox returns are compared (at most 3, often 1 on long trips).

## Run it

Python 3.12+ and a public Mapbox token (`pk.…`):

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export MAPBOX_TOKEN=pk.your_token
python manage.py runserver
pytest
```

Open <http://localhost:8000/>, or call the API:

```bash
curl -X POST http://localhost:8000/api/v1/route/ \
  -H "Content-Type: application/json" \
  -d '{"start": "New York, NY", "finish": "Los Angeles, CA"}'
```

`start` and `finish` take `City, ST` or `lat,lon`. Optional: `initial_fuel` (0–50) and `weights` (default 0.6 / 0.2 / 0.2). Errors: 400 bad input, 422 no feasible plan, 502 routing failure.

## Code map

| File | Role |
|---|---|
| `routing/services/optimizer.py` | The DP, pure logic |
| `routing/services/planner.py` | Weights, references and route selection |
| `routing/services/stations.py` | Station matching and pruning |
| `routing/services/providers.py` | Swappable routing provider |
| `routing/services/gazetteer.py` | Offline place lookup |