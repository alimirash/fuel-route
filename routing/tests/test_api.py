import numpy as np
import pytest
from rest_framework.test import APIClient

from routing.services.providers import MapboxProvider, Route

# New York -> Columbus -> St. Louis -> Oklahoma City -> Albuquerque -> Los Angeles
WAYPOINTS = [(-74.0, 40.7), (-83.0, 39.96), (-90.2, 38.6), (-97.5, 35.47),
             (-106.65, 35.08), (-118.24, 34.05)]


@pytest.fixture(autouse=True)
def fake_routes(monkeypatch):
    coords = []
    for a, b in zip(WAYPOINTS, WAYPOINTS[1:]):
        coords += np.linspace(a, b, 3000).tolist()
    monkeypatch.setattr(MapboxProvider, "routes", lambda *_: [Route(2800, 2500, coords)])


def post(**extra):
    body = {"start": "New York, NY", "finish": "Los Angeles, CA", **extra}
    return APIClient().post("/api/v1/route/", body, format="json")


def test_cross_country_plan_and_map():
    data = post().json()
    assert len(data["fuel_stops"]) >= 4
    assert float(data["total_fuel_cost"]) == pytest.approx(
        sum(float(s["cost"]) for s in data["fuel_stops"]))
    assert 50 + data["total_gallons_purchased"] >= data["fuel_consumed_gallons"] - 0.01
    page = APIClient().get(data["map_url"])
    assert page.status_code == 200 and b"mapbox-gl" in page.content


@pytest.mark.parametrize("extra", [
    {"initial_fuel": 51}, {"weights": {"cost": 1, "distance": 1, "time": 0}},
    {"start": "Atlantis, ZZ"}, {"start": "51.5,-0.12"},
])
def test_invalid_input(extra):
    assert post(**extra).status_code == 400


def test_places_and_secret_token_is_never_rendered(settings):
    assert "New York, NY" in APIClient().get("/api/v1/places/?q=new yo").json()
    settings.MAPBOX_TOKEN = "sk.secret"
    assert b"sk.secret" not in APIClient().get("/").content


def test_tank_levels_are_consistent():
    for stop in post().json()["fuel_stops"]:
        assert 0 <= stop["arrival_gallons"] <= stop["arrival_gallons"] + stop["gallons"] <= 50.1


def test_nearest_place_returns_a_readable_label():
    response = APIClient().get(
        "/api/v1/places/nearest/", {"lat": 39.7555, "lon": -84.21327}
    )
    data = response.json()
    assert response.status_code == 200
    assert data["label"] == "Near Dayton, OH"
    assert (data["lat"], data["lon"]) == (39.7555, -84.21327)


@pytest.mark.parametrize("params", [
    {},
    {"lat": "39.75"},
    {"lat": "north", "lon": "-84.21"},
    {"lat": "nan", "lon": "0"},
])
def test_nearest_place_rejects_invalid_coordinates(params):
    assert APIClient().get("/api/v1/places/nearest/", params).status_code == 400


def test_nearest_place_rejects_points_outside_the_usa():
    response = APIClient().get(
        "/api/v1/places/nearest/", {"lat": 51.5074, "lon": -0.1278}
    )
    assert response.status_code == 400
    assert "outside the USA" in response.json()["detail"]
