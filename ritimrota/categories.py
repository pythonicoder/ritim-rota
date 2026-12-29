"""Interests: OpenStreetMap tags, visit durations and scoring settings."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Category:
    key: str
    osm_filters: tuple[str, ...]
    visit_minutes: int
    indoor: bool
    # The value of each additional stop of the same type is multiplied by this factor.
    # Low means "one coffee is enough", high means "three monuments are fine".
    repeat_decay: float
    # Fallback hours when OSM has none. None: can be visited at any time.
    default_hours: tuple[int, int] | None = None


CATEGORIES: dict[str, Category] = {
    c.key: c
    for c in (
        Category(
            "history",
            (
                '["historic"~"^(monument|castle|ruins|archaeological_site|memorial|city_gate|fort|'
                'tower|palace|mosque|church|building|citywalls|aqueduct)$"]',
                '["tourism"="attraction"]',
            ),
            15,
            False,
            0.85,
        ),
        Category("museum", ('["tourism"="museum"]',), 45, True, 0.6, (10, 17)),
        Category(
            "art",
            ('["tourism"~"^(gallery|artwork)$"]', '["amenity"~"^(theatre|arts_centre)$"]'),
            15,
            True,
            0.75,
        ),
        Category("park", ('["leisure"~"^(park|garden)$"]',), 20, False, 0.6),
        Category("view", ('["tourism"="viewpoint"]',), 10, False, 0.75),
        Category("cafe", ('["amenity"="cafe"]',), 30, True, 0.3, (9, 23)),
        Category("food", ('["amenity"="restaurant"]',), 45, True, 0.15, (11, 23)),
        Category(
            "books", ('["shop"~"^(books|music)$"]',), 15, True, 0.5, (10, 20)
        ),
    )
}


def classify(tags: dict[str, str], wanted: list[str]) -> str | None:
    """Maps OSM tags to one of the categories the user selected."""
    tourism, amenity = tags.get("tourism"), tags.get("amenity")
    matches = {
        "museum": tourism == "museum",
        "view": tourism == "viewpoint",
        "cafe": amenity == "cafe",
        "food": amenity == "restaurant",
        "books": tags.get("shop") in {"books", "music"},
        "art": tourism in {"gallery", "artwork"} or amenity in {"theatre", "arts_centre"},
        "park": tags.get("leisure") in {"park", "garden"} and amenity != "place_of_worship",
        "history": "historic" in tags or tourism == "attraction",
    }
    return next((key for key, hit in matches.items() if hit and key in wanted), None)
