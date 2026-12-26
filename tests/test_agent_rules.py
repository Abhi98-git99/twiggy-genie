"""The agent's code-side rules, without any model."""

import pytest

from app.agent import constraints
from app.agent.confirm import is_clear_yes
from app.agent.llm import add_tool_delta, without_extras
from app.agent.loop import HINGLISH


@pytest.mark.parametrize(
    "text",
    [
        "yes",
        "Yes!",
        "y",
        "haan",
        "ha",
        "confirm",
        "place it",
        "go ahead",
        "ok order it",
        "yes please",
        "haan kar do",
        "yes, place the order",
    ],
)
def test_clear_yes(text):
    assert is_clear_yes(text)


@pytest.mark.parametrize(
    "text",
    [
        "yes but make it two",
        "yes?",
        "not yet",
        "no",
        "ok",
        "yes and add a coke",
        "2 yes",
        "don't place it",
        "yes, not that one",
        "is it spicy",
        "order it tomorrow",
        "",
        "nahi",
    ],
)
def test_not_a_clear_yes(text):
    assert not is_clear_yes(text)


@pytest.mark.parametrize(
    "text,max_total",
    [
        ("something spicy under 300 that arrives in 30 minutes", 300),
        ("dinner under ₹350", 350),
        ("kuch teekha 300 ke andar", 300),
        ("budget of rs. 500 please", 500),
        ("deliver within 30 minutes", None),
        ("order 10 paneer biryanis", None),
        ("less than 20 min", None),
    ],
)
def test_stated_limit(text, max_total):
    assert constraints.extract(text)["max_total"] == max_total


@pytest.mark.parametrize(
    "text,allergens",
    [
        ("no peanuts, I am vegetarian", ["peanut"]),
        ("a dinner without dairy", ["dairy"]),
        ("I am allergic to soy", ["soy"]),
        ("jain food, gluten free", ["gluten"]),
        ("bina moongfali", ["peanut"]),
        ("mujhe moongfali se allergy hai", ["peanut"]),
        ("no nuts or eggs please", ["egg", "peanut", "tree_nut"]),
        ("my doctor says peanuts are fine now", []),
        ("egg fried rice please", []),
        ("I am not allergic to soy", []),
    ],
)
def test_stated_allergies(text, allergens):
    assert constraints.extract(text)["exclude_allergens"] == allergens


@pytest.mark.parametrize(
    "text,diet",
    [
        ("I am vegetarian", "veg"),
        ("get me a light jain lunch", "jain"),
        ("non-veg biryani", None),
        ("not vegetarian today", None),
        ("veg biryani please", None),  # a dish, not a statement about the eater
    ],
)
def test_stated_diet(text, diet):
    assert constraints.extract(text)["diet"] == diet


def test_code_adds_restrictions_the_model_forgot():
    said = constraints.extract("spicy under 300, no peanuts")
    args = constraints.apply("add_to_cart", {"dish_id": "D0001"}, said, None)
    assert args == {"dish_id": "D0001", "max_total": 300, "exclude_allergens": ["peanut"]}


def test_profile_budget_is_not_turned_into_a_hard_limit():
    said = constraints.extract("order 10 paneer biryanis")
    args = constraints.apply("add_to_cart", {"dish_id": "D0001", "max_total": 400}, said, 400)
    assert "max_total" not in args


def test_stream_fragments_with_and_without_index():
    calls = []
    add_tool_delta(calls, {"index": 0, "id": "a", "function": {"name": "f", "arguments": '{"x"'}})
    add_tool_delta(calls, {"index": 0, "function": {"arguments": ":1}"}})
    assert calls[0]["function"] == {"name": "f", "arguments": '{"x":1}'}
    gemini = []
    for call_id in ("a", "b"):
        add_tool_delta(
            gemini,
            {
                "id": call_id,
                "function": {"name": "f", "arguments": "{}"},
                "extra_content": {"google": {"thought_signature": call_id}},
            },
        )
    assert [c["extra_content"]["google"]["thought_signature"] for c in gemini] == ["a", "b"]
    message = {"role": "assistant", "tool_calls": gemini}
    assert "extra_content" not in without_extras([message])[0]["tool_calls"][0]


@pytest.mark.parametrize(
    "text,hinglish",
    [
        ("what do you have for dinner?", False),
        ("order from Spice Junction 13", False),
        ("kuch teekha 300 ke andar", True),
        ("do logon ke liye chicken biryani mangwa do", True),
        ("isko do kar do", True),
    ],
)
def test_reply_language(text, hinglish):
    assert bool(HINGLISH.search(text)) is hinglish
