"""The immutable catalogue, held in memory. Loaded once at startup."""

import json
from dataclasses import dataclass
from pathlib import Path

from app.domain.types import Dish, Restaurant

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@dataclass(frozen=True)
class Catalogue:
    restaurants: dict[str, Restaurant]
    dishes: dict[str, Dish]
    menus: dict[str, tuple[Dish, ...]]  # restaurant id -> dishes


def build(restaurants: list[Restaurant], dishes: list[Dish]) -> Catalogue:
    menus: dict[str, list[Dish]] = {r.id: [] for r in restaurants}
    for dish in sorted(dishes, key=lambda d: d.id):
        menus[dish.restaurant_id].append(dish)
    return Catalogue(
        restaurants={r.id: r for r in sorted(restaurants, key=lambda r: r.id)},
        dishes={d.id: d for d in dishes},
        menus={key: tuple(value) for key, value in menus.items()},
    )


def load_json() -> tuple[list[dict], list[dict]]:
    read = lambda name: json.loads((DATA_DIR / name).read_text(encoding="utf-8"))  # noqa: E731
    return read("restaurants.json"), read("dishes.json")


def from_json() -> Catalogue:
    """Used by unit tests. The server loads the same rows from the database."""
    restaurants, dishes = load_json()
    return build(
        [Restaurant(**r) for r in restaurants],
        [Dish(**{**d, "allergens": frozenset(d["allergens"])}) for d in dishes],
    )
