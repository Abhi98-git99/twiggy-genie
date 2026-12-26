"""Typed results shared by the REST API and the MCP tools.

Business-rule failures are normal results with ok=False, so an agent can recover.
Raw restaurant descriptions never appear here (rule G6).
"""

from datetime import datetime

from pydantic import BaseModel

from app.domain.types import ErrorCode, Restaurant


class Result(BaseModel):
    ok: bool = True
    error_code: ErrorCode | None = None
    message: str = ""


class DishOut(BaseModel):
    dish_id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    rating: float
    prep_minutes: int


class MenuDish(DishOut):
    allowed: bool
    blocked_reasons: list[str]


class RestaurantOut(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str
    summary: str
    eta_minutes: int


class SearchRestaurant(RestaurantOut):
    dishes: list[DishOut]


class SearchResult(Result):
    applied_constraints: list[str] = []
    restaurants: list[SearchRestaurant] = []


class MenuResult(Result):
    restaurant: RestaurantOut | None = None
    dishes: list[MenuDish] = []


class CartLine(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    line_total: int


class Constraints(BaseModel):
    diet: str
    allergens: list[str]
    city: str
    max_total: int | None


class CartView(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[CartLine] = []
    total: int = 0
    eta_minutes: int | None = None
    constraints: Constraints
    warnings: list[str] = []
    version: int = 0


class CartResult(Result):
    cart: CartView | None = None


class PreviewResult(Result):
    confirmation_id: str | None = None
    expires_at: datetime | None = None
    requires_second_confirmation: bool = False
    address: str | None = None
    cart: CartView | None = None


class OrderOut(BaseModel):
    order_id: int
    status: str
    restaurant_id: str
    restaurant_name: str
    items: list[CartLine]
    total: int
    address: str
    eta_minutes: int
    placed_at: datetime
    history: list[dict]


class OrderResult(Result):
    order: OrderOut | None = None
    # Set with SECOND_CONFIRMATION_REQUIRED: only this new id can place the order.
    confirmation_id: str | None = None
    total: int | None = None


def dish_fields(dish) -> dict:
    return {
        "dish_id": dish.id,
        "name": dish.name,
        "price": dish.price,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": sorted(dish.allergens),
        "rating": dish.rating,
        "prep_minutes": dish.prep_minutes,
    }


def restaurant_fields(r: Restaurant, eta: int) -> dict:
    return {
        "restaurant_id": r.id,
        "name": r.name,
        "city": r.city,
        "cuisine": r.cuisine,
        "rating": r.rating,
        "is_open": r.is_open,
        "open_hours": r.open_hours,
        # Built from structured fields only. The dataset description is untrusted.
        "summary": f"{r.cuisine} restaurant in {r.city}, rated {r.rating}.",
        "eta_minutes": eta,
    }
