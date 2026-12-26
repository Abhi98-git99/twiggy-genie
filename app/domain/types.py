"""Closed vocabularies and value objects shared by the whole app. No DB, no LLM."""

from dataclasses import dataclass
from enum import StrEnum


class Diet(StrEnum):
    # Ordered strictest first. Each diet allows a superset of the one before it.
    JAIN = "jain"
    VEG = "veg"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class Allergen(StrEnum):
    DAIRY = "dairy"
    GLUTEN = "gluten"
    SOY = "soy"
    PEANUT = "peanut"
    TREE_NUT = "tree_nut"
    EGG = "egg"
    SHELLFISH = "shellfish"


class ErrorCode(StrEnum):
    DIET_VIOLATION = "DIET_VIOLATION"
    ALLERGEN_VIOLATION = "ALLERGEN_VIOLATION"
    RESTAURANT_CLOSED = "RESTAURANT_CLOSED"
    WRONG_CITY = "WRONG_CITY"
    OVER_MAX_TOTAL = "OVER_MAX_TOTAL"
    CART_EMPTY = "CART_EMPTY"
    CART_RESTAURANT_CONFLICT = "CART_RESTAURANT_CONFLICT"
    NOT_FOUND = "NOT_FOUND"
    CONFIRMATION_INVALID = "CONFIRMATION_INVALID"
    CONFIRMATION_EXPIRED = "CONFIRMATION_EXPIRED"
    CONFIRMATION_USED = "CONFIRMATION_USED"
    CART_CHANGED = "CART_CHANGED"
    SECOND_CONFIRMATION_REQUIRED = "SECOND_CONFIRMATION_REQUIRED"
    CANNOT_CANCEL = "CANNOT_CANCEL"
    INVALID_INPUT = "INVALID_INPUT"


ALLERGEN_WORDS: dict[str, tuple[Allergen, ...]] = {
    "dairy": (Allergen.DAIRY,),
    "milk": (Allergen.DAIRY,),
    "paneer": (Allergen.DAIRY,),
    "lactose": (Allergen.DAIRY,),
    "gluten": (Allergen.GLUTEN,),
    "wheat": (Allergen.GLUTEN,),
    "soy": (Allergen.SOY,),
    "soya": (Allergen.SOY,),
    "peanut": (Allergen.PEANUT,),
    "peanuts": (Allergen.PEANUT,),
    "groundnut": (Allergen.PEANUT,),
    "groundnuts": (Allergen.PEANUT,),
    "tree_nut": (Allergen.TREE_NUT,),
    "tree nut": (Allergen.TREE_NUT,),
    "tree nuts": (Allergen.TREE_NUT,),
    "nut": (Allergen.PEANUT, Allergen.TREE_NUT),
    "nuts": (Allergen.PEANUT, Allergen.TREE_NUT),
    "egg": (Allergen.EGG,),
    "eggs": (Allergen.EGG,),
    "shellfish": (Allergen.SHELLFISH,),
    "prawn": (Allergen.SHELLFISH,),
    "prawns": (Allergen.SHELLFISH,),
    "crab": (Allergen.SHELLFISH,),
    # Hinglish
    "moongfali": (Allergen.PEANUT,),
    "mungfali": (Allergen.PEANUT,),
    "doodh": (Allergen.DAIRY,),
    "anda": (Allergen.EGG,),
    "ande": (Allergen.EGG,),
    "kaju": (Allergen.TREE_NUT,),
    "badam": (Allergen.TREE_NUT,),
}


def normalize_allergens(words: list[str]) -> tuple[set[Allergen], list[str]]:
    """Map user words to the closed allergen set. Unknown words are returned, never dropped."""
    found: set[Allergen] = set()
    unknown: list[str] = []
    for word in words:
        matched = ALLERGEN_WORDS.get(word.strip().lower())
        if matched:
            found.update(matched)
        else:
            unknown.append(word)
    return found, unknown


CITIES: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


def normalize_city(name: str) -> str | None:
    return next((city for city in CITIES if city.lower() == name.strip().lower()), None)


@dataclass(frozen=True)
class Restaurant:
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


@dataclass(frozen=True)
class Dish:
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: frozenset[str]
    price: int
    prep_minutes: int
    rating: float


@dataclass(frozen=True)
class Violation:
    code: ErrorCode
    message: str
    dish_id: str | None = None
