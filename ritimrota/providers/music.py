"""iTunes Search API: 30-second previews, no key required."""

import random

from ..errors import ProviderError
from ..models import Track
from ..mood import Genre
from .http import DAY, CachedClient

URL = "https://itunes.apple.com/search"


async def _artist_tracks(http: CachedClient, artist: str, country: str) -> list[Track]:
    data = await http.json(
        URL,
        params={
            "term": artist,
            "entity": "song",
            "attribute": "artistTerm",
            "limit": 25,
            "country": country,
        },
        ttl=7 * DAY,
    )
    return [
        Track(
            title=item["trackName"],
            artist=item["artistName"],
            preview_url=item["previewUrl"],
            store_url=item["trackViewUrl"],
            artwork_url=item.get("artworkUrl100"),
        )
        for item in data.get("results", [])
        if item.get("previewUrl")
        and item.get("trackViewUrl")
        and item.get("artistName", "").casefold().startswith(artist.casefold())
    ]


async def soundtrack(
    http: CachedClient, genres: list[Genre], style: str, rng: random.Random
) -> list[Track | None]:
    """Picks a song per leg without repeating songs or, where possible, artists."""
    used_artists: set[str] = set()
    used_tracks: set[str] = set()
    result: list[Track | None] = []
    for genre in genres:
        if style == "mixed":
            pool = [*genre.artists["world"], *genre.artists["turkish"]]
        else:
            pool = list(genre.artists[style])
        rng.shuffle(pool)
        pool.sort(key=lambda artist: artist in used_artists)
        chosen = None
        for artist in pool[:3]:
            try:
                tracks = await _artist_tracks(http, artist, "TR")
            except ProviderError:
                break  # do not keep retrying if the service is down or rate limiting
            fresh = [t for t in tracks if t.preview_url not in used_tracks]
            if fresh:
                chosen = rng.choice(fresh)
                used_artists.add(artist)
                used_tracks.add(chosen.preview_url)
                break
        result.append(chosen)
    return result
