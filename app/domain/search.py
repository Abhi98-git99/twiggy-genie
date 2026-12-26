"""Restaurant and dish search as pure functions over the in-memory catalogue."""

import difflib
import re
from collections.abc import Callable
from dataclasses import dataclass

from app.domain import guards
from app.domain.catalogue import Catalogue
from app.domain.eta import eta_minutes
from app.domain.types import Dish, Restaurant

SPICY_FROM = 3


@dataclass(frozen=True)
class Filters:
    query: str | None = None
    cuisine: str | None = None
    veg_only: bool = False
    max_price: int | None = None
    min_rating: float | None = None
    max_eta_minutes: int | None = None
    min_spice: int | None = None
    max_spice: int | None = None


@dataclass(frozen=True)
class Match:
    dish: Dish
    restaurant: Restaurant
    eta: int


@dataclass(frozen=True)
class Result:
    matches: list[Match]
    removed_by: str | None  # the filter that left nothing, if nothing matched


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def matches_query(query: str, dish: Dish, restaurant: Restaurant) -> bool:
    haystack = " ".join(words(f"{dish.name} {restaurant.name} {restaurant.cuisine}"))
    return all(word.rstrip("s") in haystack for word in words(query))


def search(catalogue: Catalogue, rules: guards.Rules, lat: float, lng: float, f: Filters) -> Result:
    """Only dishes that are safe for this user are returned."""
    pool = [
        Match(d, r, eta_minutes([d], r, lat, lng))
        for r in catalogue.restaurants.values()
        if r.city == rules.city
        for d in catalogue.menus[r.id]
    ]
    steps: list[tuple[str, Callable[[Match], bool]]] = [
        ("open restaurants", lambda m: m.restaurant.is_open),
        (f"your {rules.diet} diet", lambda m: not guards.check_diet(m.dish, rules.diet)),
        (
            f"avoiding {', '.join(sorted(rules.allergens))}",
            lambda m: not guards.check_allergens(m.dish, rules.allergens),
        ),
    ]
    if f.cuisine:
        steps.append(
            (f"cuisine {f.cuisine}", lambda m: m.restaurant.cuisine.lower() == f.cuisine.lower())
        )
    if f.query:
        steps.append((f"text '{f.query}'", lambda m: matches_query(f.query, m.dish, m.restaurant)))
    if f.veg_only:
        steps.append(("veg only", lambda m: m.dish.veg_type == "veg"))
    if f.min_spice is not None:
        steps.append((f"spice at least {f.min_spice}", lambda m: m.dish.spice_level >= f.min_spice))
    if f.max_spice is not None:
        steps.append((f"spice at most {f.max_spice}", lambda m: m.dish.spice_level <= f.max_spice))
    if f.max_price is not None:
        steps.append((f"price up to ₹{f.max_price}", lambda m: m.dish.price <= f.max_price))
    if f.min_rating is not None:
        steps.append(
            (f"rating at least {f.min_rating}", lambda m: m.restaurant.rating >= f.min_rating)
        )
    if f.max_eta_minutes is not None:
        steps.append(
            (f"delivery within {f.max_eta_minutes} min", lambda m: m.eta <= f.max_eta_minutes)
        )

    for label, keep in steps:
        pool = [m for m in pool if keep(m)]
        if not pool:
            return Result([], label)
    return Result(pool, None)


def group_by_restaurant(matches: list[Match], limit: int, per_restaurant: int = 3):
    """Best restaurants first, each with its best few matching dishes."""
    grouped: dict[str, list[Match]] = {}
    for match in matches:
        grouped.setdefault(match.restaurant.id, []).append(match)
    ordered = sorted(
        grouped.values(),
        key=lambda ms: (-ms[0].restaurant.rating, min(m.eta for m in ms), ms[0].restaurant.id),
    )
    best = []
    for ms in ordered[:limit]:
        seen: set[str] = set()
        picks = []
        for m in sorted(ms, key=lambda m: (-m.dish.rating, m.dish.price, m.dish.id)):
            if m.dish.name not in seen and len(picks) < per_restaurant:
                seen.add(m.dish.name)
                picks.append(m)
        best.append(picks)
    return best


def closed_by_name(catalogue: Catalogue, city: str, query: str) -> Restaurant | None:
    """A restaurant the user named that exists but is closed: say so, not "not found"."""
    wanted = words(query)
    for r in catalogue.restaurants.values():
        if r.city == city and not r.is_open and wanted and wanted == words(r.name)[: len(wanted)]:
            return r
    return None


def similar_names(catalogue: Catalogue, city: str, query: str, count: int = 3) -> list[str]:
    """For a restaurant that does not exist: suggest, never substitute."""
    names = [r.name for r in catalogue.restaurants.values() if r.city == city and r.is_open]
    return difflib.get_close_matches(query, names, n=count, cutoff=0.4)
