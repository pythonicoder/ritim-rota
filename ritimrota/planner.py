"""The workflow that ties all the parts together."""

import asyncio
import random
import secrets
from datetime import UTC, datetime, timedelta

from . import mood, optimizer
from .categories import CATEGORIES
from .errors import NoRoute, ProviderError
from .geo import haversine_m
from .hours import open_windows, parse_week
from .models import Leg, Place, Poi, Stats, Stop, WalkPlan, WalkRequest, Weather
from .providers import music, osm, routing, weather
from .providers.http import CachedClient

PACE_KMH = {"slow": 3.5, "normal": 4.6, "brisk": 5.6}
MAX_CANDIDATES = 36
VARIETY_BONUS = 12.0  # slightly above the maximum place score (10)
BAD_WEATHER = {"rain", "snow", "storm"}


def search_radius(minutes: int, pace: str, round_trip: bool) -> int:
    """Search radius in metres; grows with the available time."""
    reach = PACE_KMH[pace] * 1000 * minutes / 60 * (0.22 if round_trip else 0.32)
    return round(min(3500, max(700, reach)))


def weather_factor(indoor: bool, conditions: Weather | None) -> float:
    if conditions is None or conditions.condition not in BAD_WEATHER:
        return 1.0
    return 1.25 if indoor else 0.6


def visit_windows(
    poi: Poi, start: datetime, budget: int
) -> tuple[tuple[tuple[int, int], ...] | None, bool]:
    """(opening intervals, are they estimated?)"""
    if poi.opening_hours and (week := parse_week(poi.opening_hours)):
        return tuple(open_windows(week, start, budget)), False
    default = CATEGORIES[poi.category].default_hours
    if default is None:
        return None, False
    week = {day: [(default[0] * 60, default[1] * 60)] for day in range(7)}
    return tuple(open_windows(week, start, budget)), True


def shortlist(pois: list[Poi], start: Place, radius: int, limit: int = MAX_CANDIDATES) -> list[Poi]:
    """Picks from categories in turn so 800 cafes cannot crowd out 3 museums."""

    def appeal(poi: Poi) -> float:
        distance = haversine_m(start.lat, start.lon, poi.lat, poi.lon)
        return poi.score * (1 - 0.5 * min(1.0, distance / radius))

    queues: dict[str, list[Poi]] = {}
    for poi in sorted(pois, key=appeal, reverse=True):
        queues.setdefault(poi.category, []).append(poi)
    chosen: list[Poi] = []
    while queues and len(chosen) < limit:
        for key in list(queues):
            chosen.append(queues[key].pop(0))
            if not queues[key]:
                del queues[key]
    return chosen[:limit]


def explain(poi: Poi, conditions: Weather | None, waits: bool) -> list[str]:
    reasons = []
    if poi.notable:
        reasons.append("notable")
    if poi.local:
        reasons.append("local")
    if weather_factor(poi.indoor, conditions) > 1:
        reasons.append("indoor")
    if waits:
        reasons.append("waiting")
    return reasons


class Planner:
    def __init__(self, http: CachedClient) -> None:
        self.http = http

    async def plan(self, request: WalkRequest) -> WalkPlan:
        warnings: list[str] = []
        if request.lat is not None and request.lon is not None:
            start = await osm.reverse(self.http, request.lat, request.lon, request.lang)
        else:
            start = await osm.geocode(self.http, request.place or "", request.lang)

        radius = search_radius(request.minutes, request.pace, request.round_trip)
        (conditions, start_at), pois = await asyncio.gather(
            self._weather(start, request.start_at, warnings),
            osm.find_pois(
                self.http, start.lat, start.lon, radius, request.interests, request.lang
            ),
        )

        excluded = set(request.exclude)
        windows = {p.id: visit_windows(p, start_at, request.minutes) for p in pois}
        # windows == (): never open during the walk
        open_pois = [p for p in pois if p.id not in excluded and windows[p.id][0] != ()]
        candidates = shortlist(open_pois, start, radius)
        if not candidates:
            raise NoRoute("nothing_open", "No matching place is open at this time.")

        points = [(start.lat, start.lon), *((p.lat, p.lon) for p in candidates)]
        metres, estimated = await routing.distance_matrix(self.http, points)
        metres_per_minute = PACE_KMH[request.pace] * 1000 / 60
        problem = optimizer.Problem(
            nodes=[
                optimizer.Node(
                    score=p.score * weather_factor(p.indoor, conditions),
                    visit=CATEGORIES[p.category].visit_minutes,
                    group=p.category,
                    windows=windows[p.id][0],
                )
                for p in candidates
            ],
            travel=[[d / metres_per_minute for d in row] for row in metres],
            budget=request.minutes,
            round_trip=request.round_trip,
            decay={key: c.repeat_decay for key, c in CATEGORIES.items()},
            variety_bonus=VARIETY_BONUS,
        )
        # CPU-bound work: runs in a separate thread to keep the event loop responsive.
        order = await asyncio.to_thread(optimizer.solve, problem)
        visits = problem.schedule(order)
        if not visits:
            raise NoRoute("too_short", "No stop fits in the given time.")

        path = [0, *order, *([0] if request.round_trip else [])]
        lines, straight = await routing.route_legs(self.http, [points[i] for i in path])
        if estimated or straight:
            warnings.append("routing_estimated")

        def clock(minutes: float) -> datetime:
            return start_at + timedelta(minutes=round(minutes))

        stops = [
            Stop(
                poi=candidates[v.node - 1],
                arrive=clock(v.arrive),
                begin=clock(v.begin),
                leave=clock(v.leave),
                hours_estimated=windows[candidates[v.node - 1].id][1],
                reasons=explain(candidates[v.node - 1], conditions, v.begin - v.arrive >= 1),
            )
            for v in visits
        ]

        walk_id = secrets.token_urlsafe(8)
        genres = self._genres(request, stops, conditions)
        tracks = await music.soundtrack(self.http, genres, request.music, random.Random(walk_id))
        if not any(tracks):
            warnings.append("music_unavailable")

        travel = [problem.travel[a][b] for a, b in zip(path, path[1:], strict=False)]
        legs = [
            Leg(
                distance_m=round(metres[a][b]),
                minutes=round(minutes),
                geometry=line,
                genre=genre.key,
                track=track,
            )
            for a, b, minutes, (_, line), genre, track in zip(
                path, path[1:], travel, lines, genres, tracks, strict=False
            )
        ]
        total = problem.finish(order) or 0
        visiting = sum(problem.nodes[i - 1].visit for i in order)
        waiting = sum(v.begin - v.arrive for v in visits)
        return WalkPlan(
            id=walk_id,
            request=request,
            start=start,
            start_at=start_at,
            end_at=clock(total),
            weather=conditions,
            stops=stops,
            legs=legs,
            stats=Stats(
                distance_m=sum(leg.distance_m for leg in legs),
                walk_minutes=round(sum(travel)),
                visit_minutes=round(visiting),
                wait_minutes=round(waiting),
                total_minutes=round(total),
                candidates=len(open_pois),
            ),
            warnings=warnings,
        )

    async def _weather(
        self, start: Place, start_at: datetime | None, warnings: list[str]
    ) -> tuple[Weather | None, datetime]:
        try:
            return await weather.forecast(self.http, start.lat, start.lon, start_at)
        except (ProviderError, KeyError):
            warnings.append("weather_unavailable")
            # Time zone unknown: estimate it roughly from longitude (15 degrees = 1 hour).
            local = datetime.now(UTC) + timedelta(hours=round(start.lon / 15))
            return None, start_at or local.replace(tzinfo=None, second=0, microsecond=0)

    @staticmethod
    def _genres(
        request: WalkRequest, stops: list[Stop], conditions: Weather | None
    ) -> list[mood.Genre]:
        moments = [(s.arrive.hour, s.poi.category) for s in stops]
        if request.round_trip:
            moments.append((stops[-1].leave.hour, None))
        return [
            mood.pick_genre(
                mood.target_vector(
                    request.pace,
                    hour,
                    conditions.condition if conditions else None,
                    conditions.temperature if conditions else None,
                    category,
                )
            )
            for hour, category in moments
        ]
