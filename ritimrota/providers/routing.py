"""OSRM pedestrian routing: distance matrix and route geometry."""

from ..errors import ProviderError
from ..geo import haversine_m
from .http import DAY, CachedClient

BASE = "https://routing.openstreetmap.de/routed-foot"
DETOUR = 1.35  # fallback: assumed ratio of street distance to straight-line distance
Point = tuple[float, float]


def _coords(points: list[Point]) -> str:
    return ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points)


def _estimate(a: Point, b: Point) -> float:
    return haversine_m(*a, *b) * DETOUR


async def distance_matrix(
    http: CachedClient, points: list[Point]
) -> tuple[list[list[float]], bool]:
    """(matrix in metres, is it estimated?)"""
    try:
        data = await http.json(
            f"{BASE}/table/v1/foot/{_coords(points)}", params={"annotations": "distance"}, ttl=DAY
        )
        matrix = data["distances"]
        # Unreachable pairs come back as null; make them effectively impossible.
        return [[1e7 if d is None else d for d in row] for row in matrix], False
    except (ProviderError, KeyError):
        return [[_estimate(a, b) for b in points] for a in points], True


async def route_legs(
    http: CachedClient, points: list[Point]
) -> tuple[list[tuple[float, list[Point]]], bool]:
    """List of (metres, line) between consecutive points, and whether it is estimated."""
    try:
        data = await http.json(
            f"{BASE}/route/v1/foot/{_coords(points)}",
            params={"steps": "true", "geometries": "geojson", "overview": "false"},
            ttl=DAY,
        )
        legs = []
        for leg in data["routes"][0]["legs"]:
            line: list[Point] = []
            for step in leg["steps"]:
                for lon, lat in step["geometry"]["coordinates"]:
                    if not line or line[-1] != (lat, lon):
                        line.append((lat, lon))
            legs.append((leg["distance"], line))
        return legs, False
    except (ProviderError, KeyError, IndexError):
        pairs = zip(points, points[1:], strict=False)
        return [(_estimate(a, b), [a, b]) for a, b in pairs], True
