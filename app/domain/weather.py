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


async def current(city: str) -> Weather | None:
    if not settings.weather_url:
        return None
    expires, value = _cache.get(city, (0.0, None))
    if time.monotonic() < expires:
        return value
    lat, lng = CITIES[city]
    params = {"latitude": lat, "longitude": lng, "current": "temperature_2m,weather_code"}
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            response = await client.get(settings.weather_url, params=params)
            response.raise_for_status()
        now = response.json()["current"]
        temperature = float(now["temperature_2m"])
        value = Weather(temperature, condition_for(int(now["weather_code"]), temperature))
        ttl = CACHE_SECONDS
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
        log.warning("weather unavailable: %s", type(error).__name__)
        value, ttl = None, RETRY_SECONDS
    _cache[city] = (time.monotonic() + ttl, value)
    return value
