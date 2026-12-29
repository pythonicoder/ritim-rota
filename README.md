# Ritim Rota

Tell it how much time you have, what you like and how fast you walk. Ritim Rota ("Rhythm Route") builds a walking tour from real map data, schedules it stop by stop, and picks a song for every stretch of the way.

![A route generated for Kadıköy, Istanbul](docs/screenshot.png)

The interface is available in English and Turkish, and it can plan walks in cities around the world.

## Features

- **Routes that fit your time:** selects and orders stops from hundreds of places, respecting your time budget and opening hours.
- **Weather-aware:** favours indoor places when it rains, snows or storms.
- **A soundtrack for the walk:** chooses a genre from the weather, time of day, pace and next stop. While a preview plays, a marker walks along the route on the map.
- **Swap a stop:** drop a place you don't like and the route is recalculated.
- **Take it with you:** shareable link, GPX export and Google Maps directions.
- **Two languages:** switch between English and Turkish at any time; shared walks open in the viewer's own language.

## Getting started

You need Python 3.11 or newer. No API keys are required.

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m ritimrota
```

Then open http://127.0.0.1:8000. Interactive API docs are at `/docs`.

With Docker:

```bash
docker build -t ritimrota .
docker run -p 8000:8000 -v ritimrota:/data ritimrota
```

## How it works

```mermaid
flowchart LR
    A[Request] --> B[Nominatim<br>location]
    B --> C[Overpass<br>places]
    B --> D[Open-Meteo<br>weather]
    C --> E[Shortlist]
    D --> E
    E --> F[OSRM<br>distance matrix]
    F --> G[Route<br>optimization]
    G --> H[Music matching<br>iTunes]
    H --> I[(SQLite)]
```

### Route optimization

The goal is not the shortest path but the **most valuable set of stops** that fits in a limited time. This is the *Orienteering Problem with Time Windows*, which is NP-hard. [`optimizer.py`](ritimrota/optimizer.py) contains two solvers:

- **GRASP:** randomized greedy construction followed by local search (2-opt, relocate, exchange). This is what the app uses.
- **Subset DP:** finds the exact optimum on small instances. It is used to measure the quality of the heuristic.

Each additional stop of the same type is worth less (a second coffee is not as valuable as the first), and every interest represented on the route earns a bonus.

Results of `python scripts/benchmark.py` (40 random instances, 11 candidate stops):

| Method | Average quality | Worst case | Optimum found | Time |
|---|---|---|---|---|
| Exact (DP) | 100% | 100% | 40/40 | 21 ms |
| Single greedy construction + local search | 98.8% | 93.2% | 18/40 | 2 ms |
| **GRASP** | **99.9%** | **99.1%** | **37/40** | 71 ms |

DP is faster at this size, but its cost roughly doubles with every extra candidate. The app considers up to 36 candidates, so it uses GRASP.

### Music selection

Walking conditions are mapped to a three-dimensional vector: energy, joy and acousticness. Each genre is a point in the same space, and the nearest one wins. The rules and artist lists are in [`mood.py`](ritimrota/mood.py).

### Resilience

- External API responses are cached in SQLite, and Nominatim receives at most one request per second.
- If the weather, music or routing service fails, a route is still produced and the user is told what is missing.
- Opening hours that are missing or cannot be parsed fall back to typical hours where the category has them, and the stop is flagged as unverified.

## Tests

```bash
pytest
ruff check .
```

The API returns language-neutral codes and the interface translates them from `static/i18n/*.json`; tests check that no translation is missing.

Tests never touch the network; every external service is replaced with fake responses. The heuristic solver is checked against the exact solver on random instances.

## Known limitations

- OpenStreetMap has no user ratings. Place scores are based on signs of prominence, such as having a Wikipedia article.
- Visit durations are fixed per category.
- Songs are 30-second previews.
- The app relies on free public servers, so it is not suitable for heavy traffic.

## Data sources

Maps and places © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL). Routing: OSRM / FOSSGIS. Weather: [Open-Meteo](https://open-meteo.com). Music previews: iTunes Search API.
