from ritimrota.mood import CATEGORY_SHIFT, GENRES, pick_genre, target_vector


def test_pace_and_weather_move_energy():
    calm = target_vector("slow", 14, "rain", 12, None)
    lively = target_vector("brisk", 14, "clear", 20, None)
    assert lively[0] > calm[0]
    assert lively[1] > calm[1]


def test_vectors_stay_in_unit_range():
    for pace in ("slow", "normal", "brisk"):
        for hour in range(24):
            for condition in ("clear", "storm", "snow", None):
                for category in CATEGORY_SHIFT:
                    vector = target_vector(pace, hour, condition, 30, category)
                    assert all(0 <= v <= 1 for v in vector)


def test_every_genre_is_reachable():
    picked = {
        pick_genre(target_vector(pace, hour, condition, 15, category)).key
        for pace in ("slow", "normal", "brisk")
        for hour in (3, 8, 13, 20)
        for condition in ("clear", "cloudy", "fog", "rain", "snow", "storm")
        for category in (*CATEGORY_SHIFT, None)
    }
    assert picked == {genre.key for genre in GENRES}
