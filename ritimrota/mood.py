"""Music mood: turns walking conditions into a mood vector, and that into a genre.

Each genre is a point in 3D space (energy, joy, acousticness; all 0-1).
A target point is computed from the conditions and the nearest genre wins.
Because it is rule-based, every choice can be explained.
"""

from dataclasses import dataclass
from math import dist

Vector = tuple[float, float, float]


@dataclass(frozen=True)
class Genre:
    key: str
    vector: Vector
    artists: dict[str, tuple[str, ...]]  # "world" | "turkish" | "instrumental"


GENRES: tuple[Genre, ...] = (
    Genre("classical", (0.15, 0.40, 0.95), {
        "world": ("Ludovico Einaudi", "Yann Tiersen", "Erik Satie"),
        "turkish": ("Fazıl Say", "Göksel Baktagir", "Tuluyhan Uğurlu"),
        "instrumental": ("Ludovico Einaudi", "Yann Tiersen", "Fazıl Say"),
    }),
    Genre("jazz", (0.35, 0.60, 0.75), {
        "world": ("Norah Jones", "Chet Baker", "Ella Fitzgerald"),
        "turkish": ("Kerem Görsev", "Jehan Barbur", "Birsen Tezer"),
        "instrumental": ("Bill Evans", "Miles Davis", "Kerem Görsev"),
    }),
    Genre("ambient", (0.20, 0.25, 0.25), {
        "world": ("Massive Attack", "Cigarettes After Sex", "Portishead"),
        "turkish": ("Büyük Ev Ablukada", "Son Feci Bisiklet", "Jakuzi"),
        "instrumental": ("Tycho", "Brian Eno", "Nils Frahm"),
    }),
    Genre("folk", (0.40, 0.45, 0.95), {
        "world": ("Simon & Garfunkel", "Nick Drake", "Fleet Foxes"),
        "turkish": ("Selda Bağcan", "Neşet Ertaş", "Bülent Ortaçgil"),
        "instrumental": ("Erkan Oğur", "Andy McKee", "John Fahey"),
    }),
    Genre("psychedelic", (0.65, 0.60, 0.50), {
        "world": ("Altın Gün", "Khruangbin", "Tame Impala"),
        "turkish": ("Barış Manço", "Erkin Koray", "Cem Karaca"),
        "instrumental": ("Khruangbin", "Moğollar", "BaBa ZuLa"),
    }),
    Genre("indie", (0.65, 0.80, 0.55), {
        "world": ("Vampire Weekend", "Belle and Sebastian", "Phoenix"),
        "turkish": ("Yüzyüzeyken Konuşuruz", "Adamlar", "Kalben"),
        "instrumental": ("Ratatat", "Tycho", "Explosions In the Sky"),
    }),
    Genre("funk", (0.90, 0.95, 0.20), {
        "world": ("Stevie Wonder", "Earth, Wind & Fire", "Daft Punk"),
        "turkish": ("Ajda Pekkan", "Athena", "Nil Karaibrahimgil"),
        "instrumental": ("Herbie Hancock", "The Meters", "Vulfpeck"),
    }),
    Genre("rock", (0.90, 0.50, 0.25), {
        "world": ("Arctic Monkeys", "The Strokes", "Franz Ferdinand"),
        "turkish": ("Duman", "Mor ve Ötesi", "Şebnem Ferah"),
        "instrumental": ("Ratatat", "Explosions In the Sky", "Mogwai"),
    }),
)

PACE_ENERGY = {"slow": -0.15, "normal": 0.0, "brisk": 0.25}
CATEGORY_SHIFT: dict[str, Vector] = {
    "history": (0.0, -0.05, 0.25),
    "museum": (-0.25, -0.10, 0.30),
    "art": (0.0, 0.0, -0.20),
    "park": (0.05, 0.15, 0.20),
    "view": (-0.10, 0.10, -0.05),
    "cafe": (-0.15, 0.05, 0.20),
    "food": (0.15, 0.20, -0.05),
    "books": (-0.15, -0.05, 0.25),
}


def target_vector(
    pace: str, hour: int, condition: str | None, temperature: float | None, category: str | None
) -> Vector:
    energy, joy, acoustic = 0.55 + PACE_ENERGY[pace], 0.60, 0.50

    if hour < 6 or hour >= 22:
        energy, joy, acoustic = energy - 0.25, joy - 0.20, acoustic - 0.15
    elif hour < 10:
        energy, acoustic = energy - 0.10, acoustic + 0.15
    elif hour >= 18:
        energy, joy = energy - 0.05, joy - 0.05

    shift = {
        "clear": (0.10, 0.20, 0.0),
        "cloudy": (-0.05, -0.05, 0.05),
        "fog": (-0.20, -0.20, -0.10),
        "rain": (-0.15, -0.20, 0.10),
        "snow": (-0.20, 0.0, 0.25),
        "storm": (0.15, -0.30, -0.20),
    }.get(condition or "", (0.0, 0.0, 0.0))
    energy, joy, acoustic = energy + shift[0], joy + shift[1], acoustic + shift[2]

    if temperature is not None and temperature >= 28:
        joy += 0.05
        energy -= 0.05
    if category:
        delta = CATEGORY_SHIFT[category]
        energy, joy, acoustic = energy + delta[0], joy + delta[1], acoustic + delta[2]

    return tuple(round(min(1.0, max(0.0, v)), 3) for v in (energy, joy, acoustic))


def pick_genre(vector: Vector) -> Genre:
    return min(GENRES, key=lambda genre: dist(genre.vector, vector))
