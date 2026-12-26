"""Read-only catalogue operations: search and menu, filtered by what is safe for this user."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Cart
from app.domain import guards, schemas, search
from app.domain.catalogue import Catalogue
from app.domain.eta import eta_minutes
from app.domain.services import fail, get_profile, rules_for
from app.domain.types import Allergen, ErrorCode, normalize_allergens

PARTIAL_MENU = "Each lists at most 3 matching dishes; get_menu has the full menu."


def _constraints(rules: guards.Rules, f: search.Filters) -> list[str]:
    applied = [f"city={rules.city}", f"diet={rules.diet}"]
    if rules.allergens:
        applied.append(f"no {', '.join(sorted(rules.allergens))}")
    applied += [f"{name}={value}" for name, value in vars(f).items() if value not in (None, False)]
    return applied


async def search_restaurants(
    db: AsyncSession,
    catalogue: Catalogue,
    user_id: int,
    filters: search.Filters,
    exclude_allergens: list[str] | None = None,
    limit: int = 5,
) -> schemas.SearchResult:
    allergens, unknown = normalize_allergens(exclude_allergens or [])
    if unknown:
        return fail(
            schemas.SearchResult,
            ErrorCode.INVALID_INPUT,
            f"Unknown allergen {unknown}. Allowed: {', '.join(Allergen)}.",
        )
    profile = await get_profile(db, user_id)
    cart = await db.scalar(select(Cart).where(Cart.user_id == user_id))
    rules = rules_for(profile, cart, allergens=allergens)
    found = search.search(catalogue, rules, profile.lat, profile.lng, filters)
    applied = _constraints(rules, filters)
    if not found.matches:
        message = f"No match in {rules.city}: nothing left after filtering by {found.removed_by}."
        closed = filters.query and search.closed_by_name(catalogue, rules.city, filters.query)
        if closed:
            message = f"{closed.name} is closed right now and cannot take orders."
        elif filters.query:
            similar = search.similar_names(catalogue, rules.city, filters.query)
            if similar:
                message += f" Restaurants with a similar name: {', '.join(similar)}."
        return schemas.SearchResult(message=message, applied_constraints=applied)
    groups = search.group_by_restaurant(found.matches, max(1, min(limit, 10)))
    restaurants = [
        schemas.SearchRestaurant(
            **schemas.restaurant_fields(ms[0].restaurant, max(m.eta for m in ms)),
            dishes=[schemas.DishOut(**schemas.dish_fields(m.dish)) for m in ms],
        )
        for ms in groups
    ]
    return schemas.SearchResult(
        message=f"{len(restaurants)} restaurants. {PARTIAL_MENU}",
        applied_constraints=applied,
        restaurants=restaurants,
    )


async def get_menu(
    db: AsyncSession, catalogue: Catalogue, user_id: int, restaurant_id: str
) -> schemas.MenuResult:
    profile = await get_profile(db, user_id)
    restaurant = catalogue.restaurants.get(restaurant_id)
    if restaurant is None:
        return fail(
            schemas.MenuResult, ErrorCode.NOT_FOUND, f"No restaurant with id {restaurant_id}."
        )
    cart = await db.scalar(select(Cart).where(Cart.user_id == user_id))
    rules = rules_for(profile, cart)
    dishes = []
    for dish in catalogue.menus[restaurant_id]:
        reasons = [v.message for v in guards.check_dish(dish, restaurant, rules)]
        dishes.append(
            schemas.MenuDish(
                **schemas.dish_fields(dish), allowed=not reasons, blocked_reasons=reasons
            )
        )
    eta = eta_minutes(list(catalogue.menus[restaurant_id]), restaurant, profile.lat, profile.lng)
    return schemas.MenuResult(
        restaurant=schemas.RestaurantOut(**schemas.restaurant_fields(restaurant, eta)),
        dishes=dishes,
    )
