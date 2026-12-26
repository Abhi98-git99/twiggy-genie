"""Suggestions are chosen by code and are safe for the user."""

from datetime import UTC, datetime

import pytest

from app.agent.suggesting import is_suggestion_request
from app.domain import guards, suggest, weather
from app.domain.types import CITIES, Diet


@pytest.mark.parametrize(
    "hour_utc, meal",
    [(2, "breakfast"), (7, "lunch"), (11, "snack"), (15, "dinner"), (18, "late night")],
)
def test_meal_follows_india_time(hour_utc, meal):
    assert suggest.meal_at(datetime(2026, 12, 26, hour_utc, 0, tzinfo=UTC)) == meal


@pytest.mark.parametrize(
    "code, temperature, condition",
    [(63, 25, "rainy"), (0, 36, "hot"), (3, 15, "cool"), (1, 26, "mild")],
)
def test_weather_conditions(code, temperature, condition):
    assert weather.condition_for(code, temperature) == condition


def test_picks_obey_diet_and_allergies(catalogue):
    rules = guards.Rules(diet=Diet.JAIN, allergens=frozenset({"dairy"}), city="Pune")
    for wanted in [w for _, w in suggest.MEALS.values()]:
        picks = suggest.pick(catalogue, rules, *CITIES["Pune"], wanted)
        for match in picks:
            assert not guards.check_dish(match.dish, match.restaurant, rules)
        assert len({m.restaurant.id for m in picks}) == len(picks)


@pytest.mark.parametrize(
    "message, expected",
    [
        ("Suggest something", True),
        ("what should I eat tonight?", True),
        ("kya khaun", True),
        ("suggest a spicy dish under 200", False),
        ("order one masala dosa", False),
        ("something nice", False),
    ],
)
def test_only_a_bare_request_is_answered_by_code(message, expected):
    assert is_suggestion_request(message) is expected
