"""Current weather for a city, from the free Open-Meteo API.

Only the city centre's coordinates are sent, never the user's address. If the service is slow
or down, suggestions simply go by the time of day.
"""

import logging
import time
from dataclasses import dataclass

import httpx

from app.config import settings
from app.domain.types import CITIES

log = logging.getLogger("genie.weather")
CACHE_SECONDS = 30 * 60
RETRY_SECONDS = 5 * 60
TIMEOUT_SECONDS = 8  # the free service can be slow from the other side of the world
RAIN_CODES = frozenset({*range(51, 68), *range(80, 83), *range(95, 100)})  # WMO weather codes
HOT_FROM, COOL_UPTO = 32.0, 20.0


@dataclass(frozen=True)
class Weather:
    temperature: float
    condition: str  # "rainy", "hot", "cool" or "mild"


def condition_for(code: int, temperature: float) -> str:
    if code in RAIN_CODES:
        return "rainy"
    if temperature >= HOT_FROM:
        return "hot"
    return "cool" if temperature <= COOL_UPTO else "mild"


_cache: dict[str, tuple[float, Weather | None]] = {}
last_error: str | None = None  # why the latest lookup failed; shown in the API response


async def current(city: str) -> Weather | None:
    global last_error
    if not settings.weather_url:
        return None
    expires, value = _cache.get(city, (0.0, None))
    if time.monotonic() < expires:
        return value
    lat, lng = CITIES[city]
    params = {"latitude": lat, "longitude": lng, "current": "temperature_2m,weather_code"}
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.get(settings.weather_url, params=params)
            response.raise_for_status()
        now = response.json()["current"]
        temperature = float(now["temperature_2m"])
        value = Weather(temperature, condition_for(int(now["weather_code"]), temperature))
        ttl, last_error = CACHE_SECONDS, None
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
        response = getattr(error, "response", None)
        status = f" {response.status_code}" if response is not None else ""
        last_error = type(error).__name__ + status
        log.warning("weather unavailable: %s", last_error)
        value, ttl = None, RETRY_SECONDS
    _cache[city] = (time.monotonic() + ttl, value)
    return value
