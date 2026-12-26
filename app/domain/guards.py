"""Every safety rule, as pure functions. No DB, no LLM, no network.

The same functions run at add, update, preview and place.
"""

from dataclasses import dataclass

from app.domain.types import Diet, Dish, ErrorCode, Restaurant, Violation

HIGH_VALUE_LIMIT = 2000  # rupees; strictly above this needs a second confirmation
STRICTNESS = list(Diet)  # strictest first


@dataclass(frozen=True)
class Rules:
    """What one cart or search must obey: profile and chat restrictions already combined."""

    diet: Diet
    allergens: frozenset[str]
    city: str
    max_total: int | None = None


def strictest_diet(*diets: str | None) -> Diet:
    """G8: a restriction can only tighten. Diets are nested, so the strictest one wins."""
    return min((Diet(d) for d in diets if d), key=STRICTNESS.index, default=Diet.NONVEG)


def tightest_total(*limits: int | None) -> int | None:
    return min((x for x in limits if x is not None), default=None)


def check_diet(dish: Dish, diet: Diet) -> Violation | None:
    """G1."""
    allowed = {
        Diet.VEG: dish.veg_type == "veg",
        Diet.JAIN: dish.veg_type == "veg" and dish.jain_friendly,
        Diet.EGGETARIAN: dish.veg_type in ("veg", "egg"),
        Diet.NONVEG: True,
    }[diet]
    if allowed:
        return None
    why = "not Jain-friendly" if diet == Diet.JAIN and dish.veg_type == "veg" else dish.veg_type
    return Violation(
        ErrorCode.DIET_VIOLATION,
        f"{dish.name} is {why}, which a {diet} diet does not allow.",
        dish.id,
    )


def check_allergens(dish: Dish, allergens: frozenset[str]) -> Violation | None:
    """G2. There is deliberately no override argument."""
    hit = sorted(dish.allergens & allergens)
    if not hit:
        return None
    return Violation(
        ErrorCode.ALLERGEN_VIOLATION,
        f"{dish.name} contains {', '.join(hit)}, which you are avoiding.",
        dish.id,
    )


def check_restaurant(restaurant: Restaurant, city: str) -> list[Violation]:
    """G3. `is_open` is the only authority on open or closed; open_hours is display text."""
    found = []
    if not restaurant.is_open:
        found.append(Violation(ErrorCode.RESTAURANT_CLOSED, f"{restaurant.name} is closed."))
    if restaurant.city != city:
        found.append(
            Violation(
                ErrorCode.WRONG_CITY,
                f"{restaurant.name} is in {restaurant.city}; you can only order in {city}.",
            )
        )
    return found


def check_dish(dish: Dish, restaurant: Restaurant, rules: Rules) -> list[Violation]:
    found = check_restaurant(restaurant, rules.city)
    for violation in (check_diet(dish, rules.diet), check_allergens(dish, rules.allergens)):
        if violation:
            found.append(violation)
    return found


def check_total(total: int, max_total: int | None) -> Violation | None:
    """G5: a limit the user stated in conversation blocks."""
    if max_total is None or total <= max_total:
        return None
    return Violation(
        ErrorCode.OVER_MAX_TOTAL,
        f"Total ₹{total} is above the ₹{max_total} limit you set.",
    )


def check_cart(items: list[tuple[Dish, int]], restaurant: Restaurant, rules: Rules):
    """All violations of a whole cart: each dish, then the total."""
    found: list[Violation] = check_restaurant(restaurant, rules.city)
    for dish, _ in items:
        for violation in (check_diet(dish, rules.diet), check_allergens(dish, rules.allergens)):
            if violation:
                found.append(violation)
    over = check_total(cart_total(items), rules.max_total)
    if over:
        found.append(over)
    return found


def cart_total(items: list[tuple[Dish, int]]) -> int:
    return sum(dish.price * quantity for dish, quantity in items)


def needs_second_confirmation(total: int) -> bool:
    """G4."""
    return total > HIGH_VALUE_LIMIT


def budget_warnings(total: int, default_budget: int | None) -> list[str]:
    """G5: the profile's default budget only warns."""
    if default_budget is None or total <= default_budget:
        return []
    return [f"OVER_BUDGET: ₹{total} is above your usual budget of ₹{default_budget}."]
