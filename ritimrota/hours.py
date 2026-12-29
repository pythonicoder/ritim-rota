"""Parser for the commonly used subset of the OSM `opening_hours` syntax.

Supported: `24/7`, `Mo-Fr 09:00-18:00`, `Mo,We 10:00-13:00,14:00-19:00; Su off`,
and ranges that cross midnight. Anything unsupported returns None: saying
"unknown" is better than misreading the hours.
"""

import re
from datetime import datetime, timedelta

DAYS = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
DAY_MIN = 24 * 60
Interval = tuple[int, int]
Week = dict[int, list[Interval]]

_DAY = r"(?:Mo|Tu|We|Th|Fr|Sa|Su)"
_DAY_LIST = rf"{_DAY}(?:-{_DAY})?(?:\s*,\s*{_DAY}(?:-{_DAY})?)*"
_TIME = r"\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}"
_RULE = re.compile(
    rf"^(?:(?P<days>{_DAY_LIST})\s*)?(?P<times>off|closed|{_TIME}(?:\s*,\s*{_TIME})*)$"
)


def _parse_days(text: str | None) -> list[int]:
    if not text:
        return list(range(7))
    result: list[int] = []
    for part in text.replace(" ", "").split(","):
        first, _, last = part.partition("-")
        start = DAYS.index(first)
        length = (DAYS.index(last) - start) % 7 if last else 0
        result += [(start + i) % 7 for i in range(length + 1)]
    return result


def _parse_times(text: str) -> list[Interval] | None:
    if text in {"off", "closed"}:
        return []
    intervals = []
    for part in text.split(","):
        h1, m1, h2, m2 = map(int, re.findall(r"\d+", part))
        if h1 > 24 or h2 > 48 or m1 > 59 or m2 > 59:
            return None
        start, end = h1 * 60 + m1, h2 * 60 + m2
        if end <= start:  # e.g. 18:00-02:00
            end += DAY_MIN
        intervals.append((start, end))
    return intervals


def parse_week(spec: str) -> Week | None:
    spec = spec.strip()
    if spec == "24/7":
        return {d: [(0, DAY_MIN)] for d in range(7)}
    week: Week = {d: [] for d in range(7)}
    parsed_any = False
    for raw in spec.split(";"):
        rule = raw.strip()
        if not rule or re.match(r"^(PH|SH)\b(?!\s*,)", rule):  # holiday rules
            continue
        match = _RULE.match(rule)
        if not match:
            return None
        times = _parse_times(match["times"])
        if times is None:
            return None
        for day in _parse_days(match["days"]):
            week[day] = times  # later rules override earlier ones
        parsed_any = True
    return week if parsed_any else None


def open_windows(week: Week, start: datetime, budget: int) -> list[Interval]:
    """Converts weekly hours to minute intervals relative to the start of the walk."""
    midnight = start.replace(hour=0, minute=0, second=0, microsecond=0)
    windows: list[Interval] = []
    for offset in range(-1, 3):
        day = midnight + timedelta(days=offset)
        base = round((day - start).total_seconds() / 60)
        for opens, closes in week[day.weekday()]:
            low, high = max(0, base + opens), min(budget, base + closes)
            if low < high:
                windows.append((low, high))
    merged: list[Interval] = []
    for low, high in sorted(windows):
        if merged and low <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(high, merged[-1][1]))
        else:
            merged.append((low, high))
    return merged
