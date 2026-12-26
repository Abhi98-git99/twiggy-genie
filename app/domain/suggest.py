"""What to eat now: chosen by code from the time of day and the weather, never by a model.

Picks come from the same search as everything else, so they obey diet and allergies.
"""

from datetime import UTC, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Cart
from app.domain import guards, search, weather
from app.domain.catalogue import Catalogue
from app.domain.services import get_profile, rules_for
from app.domain.types import CITIES

IST = timezone(timedelta(hours=5, minutes=30))  # every city we serve is in India
LIMIT = 3

# meal: (first hour, dishes that suit it)
MEALS = {
    "late night": (0, ("noodles", "kathi roll", "brownie", "fried rice")),
    "breakfast": (5, ("masala dosa", "idli", "upma", "medu vada")),
    "lunch": (11, ("thali", "biryani", "dal makhani", "bowl")),
    "snack": (16, ("chaat", "vada pav", "bhel puri", "pav bhaji")),
    "dinner": (19, ("biryani", "paneer", "curry", "noodles")),
}
WEATHER_DISHES = {
    "rainy": ("vada pav", "medu vada", "manchurian"),
    "hot": ("fruit custard", "salad", "rasmalai"),
    "cool": ("khichdi", "gulab jamun", "dal makhani"),
    "mild": (),
}


def meal_at(moment: datetime) -> str:
    hour = moment.astimezone(IST).hour
    if hour >= 23:
        return "late night"
    return [name for name, (start, _) in MEALS.items() if hour >= start][-1]


def pick(
    catalogue: Catalogue,
    rules: guards.Rules,
    lat: float,
    lng: float,
    wanted: tuple[str, ...],
    limit: int = LIMIT,
) -> list[search.Match]:
    """One dish per wanted word, from different restaurants: best rated, then quickest."""
    picks: list[search.Match] = []
    for word in wanted:
        used = {m.restaurant.id for m in picks}
        found = search.search(catalogue, rules, lat, lng, search.Filters(query=word)).matches
        fresh = [m for m in found if m.restaurant.id not in used]
        if fresh:
            picks.append(min(fresh, key=lambda m: (-m.dish.rating, m.eta, m.dish.id)))
        if len(picks) == limit:
            break
    return picks


def headline(meal: str, now: weather.Weather | None, city: str) -> str:
    if now is None:
        return f"It's {meal} time in {city}."
    mood = "" if now.condition == "mild" else f"{now.condition} and "
    return f"It's {meal} time and {mood}{round(now.temperature)}°C in {city}."


async def suggestions(
    db: AsyncSession,
    catalogue: Catalogue,
    user_id: int,
    moment: datetime | None = None,
    reported: weather.Weather | None = None,
) -> dict:
    profile = await get_profile(db, user_id)
    cart = await db.scalar(select(Cart).where(Cart.user_id == user_id))
    rules = rules_for(profile, cart)
    meal = meal_at(moment or datetime.now(UTC))
    # `reported` is what the browser fetched when the weather service refused the server.
    now = await weather.current(profile.city) or reported
    # Weather first (at most two places), then the time of day fills the rest.
    picks = pick(
        catalogue,
        rules,
        profile.lat,
        profile.lng,
        WEATHER_DISHES[now.condition][:2] + MEALS[meal][1] if now else MEALS[meal][1],
    )
    return {
        "meal": meal,
        "weather": {"temperature": now.temperature, "condition": now.condition} if now else None,
        "weather_error": None if now else weather.last_error,
        "city_centre": CITIES[profile.city],
        "headline": headline(meal, now, profile.city),
        "picks": [
            {
                "dish_id": m.dish.id,
                "name": m.dish.name,
                "price": m.dish.price,
                "restaurant_name": m.restaurant.name,
                "eta_minutes": m.eta,
                "order_text": f"order one {m.dish.name} from {m.restaurant.name}",
            }
            for m in picks
        ],
    }
