"""Pure domain rules against the real dataset. No database, no LLM."""

from datetime import UTC, datetime, timedelta

import pytest

from app.domain import guards, search, status
from app.domain.eta import eta_minutes
from app.domain.guards import Rules
from app.domain.types import CITIES, Diet, ErrorCode, normalize_allergens


def codes(catalogue, dish_id, diet="nonveg", allergens=(), city=None):
    dish = catalogue.dishes[dish_id]
    restaurant = catalogue.restaurants[dish.restaurant_id]
    rules = Rules(Diet(diet), frozenset(allergens), city or restaurant.city)
    return {v.code for v in guards.check_dish(dish, restaurant, rules)}


def test_dataset_counts(catalogue):
    assert len(catalogue.restaurants) == 120
    assert len(catalogue.dishes) == 3000
    assert all(len(menu) == 25 for menu in catalogue.menus.values())


@pytest.mark.parametrize(
    "dish_id,diet,allergens,expected",
    [
        ("D0002", "veg", (), {ErrorCode.DIET_VIOLATION}),
        ("D0001", "jain", (), {ErrorCode.DIET_VIOLATION}),  # veg but not Jain-friendly
        ("D0001", "veg", (), set()),
        ("D0581", "nonveg", ("shellfish",), {ErrorCode.ALLERGEN_VIOLATION}),
        ("D0156", "nonveg", ("peanut",), {ErrorCode.ALLERGEN_VIOLATION}),
        ("D0159", "nonveg", ("egg",), {ErrorCode.ALLERGEN_VIOLATION}),
        ("D0159", "veg", (), {ErrorCode.DIET_VIOLATION}),
        ("D0159", "eggetarian", (), set()),
        ("D0301", "nonveg", (), {ErrorCode.RESTAURANT_CLOSED}),  # R013 is closed
    ],
)
def test_guards_on_known_dishes(catalogue, dish_id, diet, allergens, expected):
    assert codes(catalogue, dish_id, diet, allergens) == expected


def test_wrong_city(catalogue):
    assert codes(catalogue, "D0001", city="Pune") == {ErrorCode.WRONG_CITY}


def test_restrictions_only_tighten():
    assert guards.strictest_diet("nonveg", "veg", None) == Diet.VEG
    assert guards.strictest_diet("jain", "nonveg") == Diet.JAIN
    assert guards.strictest_diet("veg", "eggetarian") == Diet.VEG
    assert guards.tightest_total(300, None, 500) == 300


def test_high_value_boundary():
    assert not guards.needs_second_confirmation(2000)
    assert guards.needs_second_confirmation(2001)


def test_stated_limit_blocks_but_profile_budget_warns():
    assert guards.check_total(301, 300).code == ErrorCode.OVER_MAX_TOTAL
    assert guards.check_total(300, 300) is None
    assert guards.budget_warnings(500, 400)[0].startswith("OVER_BUDGET")
    assert guards.budget_warnings(400, 400) == []


def test_allergen_words():
    assert normalize_allergens(["nuts"])[0] == {"peanut", "tree_nut"}
    assert normalize_allergens(["Paneer", "wheat", "prawn"])[0] == {"dairy", "gluten", "shellfish"}
    assert normalize_allergens(["mustard"]) == (set(), ["mustard"])


def test_intent_1_has_exactly_11_dishes(catalogue):
    """Vegetarian, no peanut, spicy, up to ₹300, within 30 minutes, Bengaluru."""
    rules = Rules(Diet.VEG, frozenset({"peanut"}), "Bengaluru")
    filters = search.Filters(min_spice=3, max_price=300, max_eta_minutes=30)
    result = search.search(catalogue, rules, *CITIES["Bengaluru"], filters)
    ids = {m.dish.id for m in result.matches}
    assert len(ids) == 11
    assert {"D0618", "D2114", "D2421"} <= ids


def test_search_names_the_filter_that_removed_everything(catalogue):
    rules = Rules(Diet.VEG, frozenset({"soy"}), "Pune")
    result = search.search(catalogue, rules, *CITIES["Pune"], search.Filters(cuisine="Chinese"))
    assert result.matches == [] and result.removed_by == "cuisine Chinese"


def test_missing_restaurant_gets_suggestions_not_a_substitute(catalogue):
    rules = Rules(Diet.NONVEG, frozenset(), "Bengaluru")
    filters = search.Filters(query="Spice House 7")
    assert search.search(catalogue, rules, *CITIES["Bengaluru"], filters).matches == []


def test_cart_eta_uses_the_slowest_dish(catalogue):
    menu = catalogue.menus["R001"]
    restaurant = catalogue.restaurants["R001"]
    slowest = max(menu, key=lambda d: d.prep_minutes)
    lat, lng = CITIES["Bengaluru"]
    assert eta_minutes(list(menu), restaurant, lat, lng) == eta_minutes(
        [slowest], restaurant, lat, lng
    )


@pytest.mark.parametrize(
    "seconds,expected",
    [
        (0, "PLACED"),
        (19, "PLACED"),
        (20, "ACCEPTED"),
        (60, "PREPARING"),
        (150, "OUT_FOR_DELIVERY"),
        (300, "DELIVERED"),
        (9999, "DELIVERED"),
    ],
)
def test_status_is_a_function_of_time(seconds, expected):
    placed = datetime(2026, 1, 1, tzinfo=UTC)
    assert status.status_at(placed, placed + timedelta(seconds=seconds), 1.0) == expected


def test_sim_speed_scales_time():
    placed = datetime(2026, 1, 1, tzinfo=UTC)
    assert status.status_at(placed, placed + timedelta(seconds=30), 10) == "DELIVERED"


def test_a_closed_restaurant_is_recognised_by_name(catalogue):
    assert search.closed_by_name(catalogue, "Bengaluru", "Spice Junction").id == "R013"
    assert search.closed_by_name(catalogue, "Bengaluru", "Spice Junction 13").id == "R013"
    assert search.closed_by_name(catalogue, "Bengaluru", "paneer") is None
