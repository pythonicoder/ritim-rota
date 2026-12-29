import xml.etree.ElementTree as ET

import pytest

BODY = {
    "place": "Test Meydanı",
    "minutes": 180,
    "interests": ["history", "museum", "cafe"],
    "start_at": "2030-01-02T11:00",  # Wednesday
}


def create(client, **changes):
    response = client.post("/api/walks", json={**BODY, **changes})
    assert response.status_code == 201, response.text
    return response.json()


def names(plan):
    return [stop["poi"]["name"] for stop in plan["stops"]]


def test_plan_is_complete_and_within_budget(client):
    plan = create(client, round_trip=True)
    stats = plan["stats"]
    assert len(plan["legs"]) == len(plan["stops"]) + 1
    assert stats["total_minutes"] <= 180
    assert plan["weather"]["condition"] == "clear"
    assert all(leg["track"] and len(leg["geometry"]) >= 2 for leg in plan["legs"])
    previews = [leg["track"]["preview_url"] for leg in plan["legs"]]
    assert len(previews) == len(set(previews))
    assert plan["warnings"] == []
    assert "Kapalı Kahve" not in names(plan)


def test_closed_museum_is_not_visited_on_monday(client):
    assert "Şehir Müzesi" in names(create(client))
    assert "Şehir Müzesi" not in names(create(client, start_at="2030-01-07T11:00"))


def test_excluded_place_is_replaced(client):
    assert "Eski Kule" in names(create(client))
    assert "Eski Kule" not in names(create(client, exclude=["node/1"]))


def test_unsafe_website_is_dropped(client):
    museum = next(s for s in create(client)["stops"] if s["poi"]["name"] == "Şehir Müzesi")
    assert museum["poi"]["website"] is None


def test_rain_explains_indoor_stops(client, world):
    world.weather_code = 63
    museum = next(s for s in create(client)["stops"] if s["poi"]["name"] == "Şehir Müzesi")
    assert "indoor" in museum["reasons"]


def test_place_names_follow_language(client):
    assert "Old Tower" in names(create(client, lang="en"))
    assert "Eski Kule" in names(create(client, lang="tr"))


def test_saved_walk_and_gpx(client):
    plan = create(client)
    assert client.get(f"/api/walks/{plan['id']}").json() == plan
    response = client.get(f"/api/walks/{plan['id']}/gpx")
    root = ET.fromstring(response.content)
    assert len(root.findall("{*}wpt")) == len(plan["stops"])
    assert client.get("/api/walks/yok").status_code == 404


def test_second_request_uses_cache(client, world):
    create(client, music="turkish")
    before = [h for h in world.calls if h != "itunes.apple.com"]
    create(client, music="turkish")
    assert [h for h in world.calls if h != "itunes.apple.com"] == before


@pytest.mark.parametrize(
    ("host", "warning"),
    [
        ("routing.openstreetmap.de", "routing_estimated"),
        ("api.open-meteo.com", "weather_unavailable"),
        ("itunes.apple.com", "music_unavailable"),
    ],
)
def test_optional_services_may_fail(client, world, host, warning):
    world.down.add(host)
    plan = create(client)
    assert plan["stops"]
    assert plan["warnings"] == [warning]


def test_overpass_mirror_is_used(client, world):
    world.down.add("overpass-api.de")
    assert create(client)["stops"]
    world.down.add("overpass.private.coffee")
    response = client.post("/api/walks", json={**BODY, "minutes": 60})
    assert response.status_code == 502


def test_map_point_works_even_without_a_name(client, world):
    world.down.add("nominatim.openstreetmap.org")
    plan = create(client, place=None, lat=41.0, lon=29.0)
    assert plan["start"]["name"] == ""


def test_unknown_place_and_empty_area(client):
    missing = client.post("/api/walks", json={**BODY, "place": "yok"})
    assert missing.status_code == 404
    assert missing.json()["code"] == "place_not_found"
    assert missing.json()["params"] == {"query": "yok"}
    assert client.post("/api/walks", json={**BODY, "interests": ["books"]}).status_code == 422


@pytest.mark.parametrize(
    "bad",
    [{"minutes": 5}, {"interests": []}, {"interests": ["uzay"]}, {"place": " "}, {"lat": 41}],
)
def test_invalid_input(client, bad):
    assert client.post("/api/walks", json={**BODY, **bad}).status_code == 422


def test_pages_are_served(client):
    assert "Ritim Rota" in client.get("/").text
    assert client.get("/api/health").json() == {"status": "ok"}
    assert len(client.get("/api/categories").json()) == 8
