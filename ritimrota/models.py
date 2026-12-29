"""Request and response schemas of the API."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .categories import CATEGORIES

Pace = Literal["slow", "normal", "brisk"]
Lang = Literal["tr", "en"]
MusicStyle = Literal["mixed", "world", "turkish", "instrumental"]


class WalkRequest(BaseModel):
    """Either `place` or `lat`+`lon` is required."""

    place: Annotated[str, Field(max_length=120)] | None = None
    lat: Annotated[float, Field(ge=-85, le=85)] | None = None
    lon: Annotated[float, Field(ge=-180, le=180)] | None = None
    minutes: Annotated[int, Field(ge=45, le=480)] = 180
    interests: Annotated[list[str], Field(min_length=1, max_length=8)] = ["history", "cafe"]
    pace: Pace = "normal"
    round_trip: bool = False
    music: MusicStyle = "mixed"
    lang: Lang = "tr"  # preferred language for place names
    # Local time at the destination. Empty means "now".
    start_at: datetime | None = None
    exclude: Annotated[
        list[Annotated[str, Field(max_length=40)]], Field(max_length=50)
    ] = []

    @field_validator("interests")
    @classmethod
    def known_interests(cls, value: list[str]) -> list[str]:
        unknown = set(value) - CATEGORIES.keys()
        if unknown:
            raise ValueError(f"Unknown interests: {', '.join(sorted(unknown))}")
        return list(dict.fromkeys(value))

    @field_validator("start_at")
    @classmethod
    def drop_timezone(cls, value: datetime | None) -> datetime | None:
        return value.replace(tzinfo=None) if value else None

    @model_validator(mode="after")
    def has_location(self) -> "WalkRequest":
        self.place = (self.place or "").strip() or None
        if (self.lat is None) != (self.lon is None):
            raise ValueError("lat and lon must be given together")
        if self.place is None and self.lat is None:
            raise ValueError("Either place or lat and lon is required")
        return self


class Place(BaseModel):
    name: str
    lat: float
    lon: float
    country: str = "TR"


class Weather(BaseModel):
    temperature: float
    condition: Literal["clear", "cloudy", "fog", "rain", "snow", "storm"]


class Poi(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    category: str
    score: float
    opening_hours: str | None = None
    website: str | None = None
    wikipedia: str | None = None
    notable: bool = False
    local: bool = False
    indoor: bool = False


class Track(BaseModel):
    title: str
    artist: str
    preview_url: str
    store_url: str
    artwork_url: str | None = None


class Stop(BaseModel):
    poi: Poi
    arrive: datetime
    begin: datetime
    leave: datetime
    hours_estimated: bool
    reasons: list[str]  # codes, translated by the interface


class Leg(BaseModel):
    """The walk to a stop (or back to the start) and its music."""

    distance_m: int
    minutes: int
    geometry: list[tuple[float, float]]  # [lat, lon]
    genre: str  # genre key, translated by the interface
    track: Track | None = None


class Stats(BaseModel):
    distance_m: int
    walk_minutes: int
    visit_minutes: int
    wait_minutes: int
    total_minutes: int
    candidates: int


class WalkPlan(BaseModel):
    id: str
    request: WalkRequest
    start: Place
    start_at: datetime
    end_at: datetime
    weather: Weather | None
    stops: list[Stop]
    legs: list[Leg]
    stats: Stats
    warnings: list[str] = []  # codes, translated by the interface
