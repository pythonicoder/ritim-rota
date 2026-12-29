from datetime import datetime

import pytest

from ritimrota.hours import open_windows, parse_week

WEDNESDAY_9 = datetime(2030, 1, 2, 9, 0)


def test_ranges_lists_and_overrides():
    week = parse_week("Mo-Fr 09:00-12:00,13:00-18:00; We off; PH off")
    assert week[0] == [(540, 720), (780, 1080)]
    assert week[2] == []
    assert week[6] == []


def test_day_range_can_wrap_around_week():
    week = parse_week("Sa-Mo 10:00-12:00")
    assert [day for day, hours in week.items() if hours] == [0, 5, 6]


@pytest.mark.parametrize("spec", ["sunrise-sunset", "Mo-Fr", "", "by appointment", "10:00+"])
def test_unsupported_syntax_is_unknown_not_guessed(spec):
    assert parse_week(spec) is None


def test_windows_are_relative_to_start_and_clipped():
    week = parse_week("Mo-Su 10:00-18:00")
    assert open_windows(week, WEDNESDAY_9, 180) == [(60, 180)]


def test_overnight_hours_from_previous_day():
    week = parse_week("Tu 20:00-02:00")
    assert open_windows(week, datetime(2030, 1, 2, 1, 0), 120) == [(0, 60)]


def test_always_open_merges_across_midnight():
    assert open_windows(parse_week("24/7"), datetime(2030, 1, 2, 23, 0), 180) == [(0, 180)]
