"""Tests never touch the network: a fake transport stands in for every external service."""

import httpx
import pytest
from fastapi.testclient import TestClient

from ritimrota.main import create_app


def _element(i, lat, lon, **tags):
    return {"type": "node", "id": i, "lat": lat, "lon": lon, "tags": tags}


POIS = [
    _element(1, 41.001, 29.001, name="Eski Kule", historic="tower", wikipedia="tr:Eski Kule",
             **{"name:en": "Old Tower"}),
    _element(2, 41.002, 29.002, name="Şehir Müzesi", tourism="museum",
             opening_hours="Tu-Su 10:00-18:00", website="javascript:alert(1)"),
    _element(3, 41.003, 29.001, name="Köşe Kahve", amenity="cafe",
             opening_hours="Mo-Su 08:00-22:00"),
    _element(4, 41.001, 29.003, name="Zincir Kahve", amenity="cafe", brand="Zincir"),
    _element(5, 41.002, 29.000, name="Kapalı Kahve", amenity="cafe", opening_hours="off"),
    _element(6, 41.004, 29.002, name="Eski Sur", historic="citywalls"),
]


class FakeWorld:
    """Hosts added to the `down` set return 503."""

    def __init__(self):
        self.down = set()
        self.calls = []
        self.weather_code = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        host, path = request.url.host, request.url.path
        self.calls.append(host)
        if host in self.down:
            return httpx.Response(503)
        if host == "nominatim.openstreetmap.org":
            if request.url.params.get("q") == "yok":
                return httpx.Response(200, json=[])
            place = {"name": "Test Meydanı", "display_name": "Test Meydanı, Türkiye",
                     "lat": "41.0", "lon": "29.0", "address": {"country_code": "tr"}}
            return httpx.Response(200, json=place if path == "/reverse" else [place])
        if host.startswith("overpass"):
            return httpx.Response(200, json={"elements": POIS})
        if host == "api.open-meteo.com":
            hours = [f"2030-01-0{d}T{h:02}:00" for d in range(1, 8) for h in range(24)]
            return httpx.Response(200, json={
                "utc_offset_seconds": 10800,
                "hourly": {"time": hours, "weather_code": [self.weather_code] * len(hours),
                           "temperature_2m": [20.0] * len(hours)},
            })
        if host == "routing.openstreetmap.de":
            points = [tuple(map(float, p.split(","))) for p in path.split("/")[-1].split(";")]
            if "/table/" in path:
                matrix = [[(abs(a[0] - b[0]) + abs(a[1] - b[1])) * 1e5 for b in points]
                          for a in points]
                return httpx.Response(200, json={"distances": matrix})
            legs = [{"distance": 100, "steps": [{"geometry": {"coordinates": [a, b]}}]}
                    for a, b in zip(points, points[1:], strict=False)]
            return httpx.Response(200, json={"routes": [{"legs": legs}]})
        if host == "itunes.apple.com":
            artist = request.url.params["term"]
            return httpx.Response(200, json={"results": [
                {"trackName": f"Şarkı {i}", "artistName": artist, "trackViewUrl": "https://x/t",
                 "previewUrl": f"https://x/{artist}/{i}"} for i in range(5)]})
        raise AssertionError(f"Beklenmeyen istek: {request.url}")


@pytest.fixture
def world():
    return FakeWorld()


@pytest.fixture
def client(tmp_path, world):
    app = create_app(tmp_path / "test.db", httpx.MockTransport(world))
    with TestClient(app) as test_client:
        yield test_client
