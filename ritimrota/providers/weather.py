"""Open-Meteo weather and local time."""

from datetime import UTC, datetime, timedelta

from ..models import Weather
from .http import HOUR, CachedClient

URL = "https://api.open-meteo.com/v1/forecast"

# Upper bound of WMO weather codes -> condition
WMO = (
    (1, "clear"),
    (3, "cloudy"),
    (48, "fog"),
    (67, "rain"),
    (77, "snow"),
    (82, "rain"),
    (86, "snow"),
    (99, "storm"),
)


def describe(code: int, temperature: float) -> Weather:
    condition = next(name for limit, name in WMO if code <= limit)
    return Weather(temperature=temperature, condition=condition)


async def forecast(
    http: CachedClient, lat: float, lon: float, start_at: datetime | None
) -> tuple[Weather | None, datetime]:
    """Returns the weather at the start time and the local start time of the place."""
    data = await http.json(
        URL,
        params={
            "latitude": round(lat, 2),
            "longitude": round(lon, 2),
            "hourly": "temperature_2m,weather_code",
            "timezone": "auto",
            "forecast_days": 14,
        },
        ttl=HOUR,
    )
    offset = timedelta(seconds=data["utc_offset_seconds"])
    local_start = start_at or (datetime.now(UTC) + offset).replace(tzinfo=None)
    local_start = local_start.replace(second=0, microsecond=0)

    hourly = data["hourly"]
    stamp = local_start.strftime("%Y-%m-%dT%H:00")
    if stamp not in hourly["time"]:
        return None, local_start
    index = hourly["time"].index(stamp)
    code, temperature = hourly["weather_code"][index], hourly["temperature_2m"][index]
    if code is None or temperature is None:
        return None, local_start
    return describe(code, temperature), local_start
