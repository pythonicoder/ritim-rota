"""OpenStreetMap: geocoding (Nominatim) and place search (Overpass)."""

import re
from typing import Any
from urllib.parse import quote

from ..categories import CATEGORIES, classify
from ..errors import NotFound, ProviderError
from ..geo import haversine_m
from ..models import Place, Poi
from .http import DAY, CachedClient

NOMINATIM = "https://nominatim.openstreetmap.org"
OVERPASS_MIRRORS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)


def _place(item: dict[str, Any], lat: float, lon: float) -> Place:
    parts = [p.strip() for p in item["display_name"].split(",")]
    name = item.get("name") or parts[0]
    country = item.get("address", {}).get("country_code", "tr").upper()
    return Place(name=name, lat=lat, lon=lon, country=country)


async def geocode(http: CachedClient, query: str, lang: str) -> Place:
    # Nominatim usage policy: at most 1 request per second, no autocomplete.
    results = await http.json(
        f"{NOMINATIM}/search",
        params={
            "q": query,
            "format": "jsonv2",
            "limit": 1,
            "addressdetails": 1,
            "accept-language": lang,
        },
        ttl=30 * DAY,
        min_interval=1.1,
    )
    if not results:
        raise NotFound("place_not_found", f"Could not find {query!r}.", query=query)
    return _place(results[0], float(results[0]["lat"]), float(results[0]["lon"]))


async def reverse(http: CachedClient, lat: float, lon: float, lang: str) -> Place:
    """Names a point picked on the map; planning continues even if no name is found."""
    try:
        item = await http.json(
            f"{NOMINATIM}/reverse",
            params={
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "format": "jsonv2",
                "zoom": 16,
                "addressdetails": 1,
                "accept-language": lang,
            },
            ttl=30 * DAY,
            min_interval=1.1,
        )
        return _place(item, lat, lon)
    except (ProviderError, KeyError):
        return Place(name="", lat=lat, lon=lon)


def build_query(lat: float, lon: float, radius: int, interests: list[str]) -> str:
    clauses = []
    for key in interests:
        # Cafes and restaurants are dense; a smaller radius keeps the response small.
        reach = min(radius, 1500) if key in {"cafe", "food"} else radius
        for tag_filter in CATEGORIES[key].osm_filters:
            clauses.append(f'nwr(around:{reach},{lat:.5f},{lon:.5f}){tag_filter}["name"];')
    return f"[out:json][timeout:25];({''.join(clauses)});out center tags;"


def _score(tags: dict[str, str], category: str) -> float:
    """Interest score up to 10. OSM has no ratings, so it relies on signs of prominence."""
    score = 3.0
    if "wikipedia" in tags:
        score += 3
    elif "wikidata" in tags:
        score += 1.5
    if tags.get("heritage") or tags.get("tourism") == "attraction":
        score += 1.5
    if tags.get("historic") == "memorial" and "wikipedia" not in tags:
        score -= 1.5
    score += 0.5 * sum(key in tags for key in ("website", "opening_hours", "image"))
    if category in {"cafe", "food"}:
        score += 0.5 * sum(key in tags for key in ("outdoor_seating", "cuisine", "phone"))
        if "brand" in tags or "brand:wikidata" in tags:
            score -= 2  # prefer local places over chains
    return max(0.5, min(10.0, score))


def _wikipedia_url(value: str | None) -> str | None:
    match = re.fullmatch(r"([a-z-]{2,12}):(.+)", value or "")
    return f"https://{match[1]}.wikipedia.org/wiki/{quote(match[2])}" if match else None


def parse_pois(payload: dict[str, Any], interests: list[str], lang: str) -> list[Poi]:
    pois: list[Poi] = []
    for element in payload.get("elements", []):
        tags = element.get("tags", {})
        position = element.get("center", element)
        name = tags.get(f"name:{lang}") or tags.get("name")
        category = classify(tags, interests)
        if not name or not category or "lat" not in position:
            continue
        if tags.get("access") in {"private", "no"}:
            continue
        website = tags.get("website") or tags.get("contact:website")
        pois.append(
            Poi(
                id=f"{element['type']}/{element['id']}",
                name=name,
                lat=position["lat"],
                lon=position["lon"],
                category=category,
                score=_score(tags, category),
                opening_hours=tags.get("opening_hours"),
                website=website if website and re.match(r"https?://", website) else None,
                wikipedia=_wikipedia_url(tags.get("wikipedia")),
                notable="wikipedia" in tags,
                local=category in {"cafe", "food"} and "brand" not in tags,
                # Sculptures are in the art category but stand outdoors.
                indoor=CATEGORIES[category].indoor and tags.get("tourism") != "artwork",
            )
        )

    # OSM may list a place as both a node and an area; keep the higher-scoring one.
    unique: dict[str, list[Poi]] = {}
    for poi in sorted(pois, key=lambda p: (-p.score, p.id)):
        same_name = unique.setdefault(poi.name.casefold(), [])
        if all(haversine_m(poi.lat, poi.lon, o.lat, o.lon) > 200 for o in same_name):
            same_name.append(poi)
    return [poi for group in unique.values() for poi in group]


async def find_pois(
    http: CachedClient, lat: float, lon: float, radius: int, interests: list[str], lang: str
) -> list[Poi]:
    query = build_query(lat, lon, radius, interests)
    error: ProviderError | None = None
    for mirror in OVERPASS_MIRRORS:
        try:
            payload = await http.json(mirror, data={"data": query}, ttl=7 * DAY, timeout=30)
            return parse_pois(payload, interests, lang)
        except ProviderError as exc:
            error = exc
    raise ProviderError("places_unavailable", "Place data is unavailable.") from error
