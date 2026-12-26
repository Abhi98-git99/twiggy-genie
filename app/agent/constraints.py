"""Read spending limits, allergies and diet straight from the user's words.

The model is asked to pass these to the tools, but code must not depend on it remembering.
These only ever tighten the rules, so a false match can refuse a dish but never allow one.
"""

import re

from app.domain.guards import strictest_diet, tightest_total
from app.domain.types import ALLERGEN_WORDS

MONEY = r"(?:rs\.?|₹|inr)?\s*(\d{2,6})"
NOT_A_PRICE = r"(?!\s*(?:\d|min|mins|minute|minutes|km|kms|cal))"
LIMIT_PATTERNS = (
    rf"(?:under|below|less than|within|upto|up to|max|maximum|not more than|budget of|budget is|"
    rf"budget)\s*:?\s*{MONEY}{NOT_A_PRICE}",
    rf"{MONEY}\s*(?:rs|rupees|rupaye|rupay)?\s*(?:ke\s+)?(?:andar|ander|tak|se kam|se neeche)\b",
)

# Words that are food names rather than allergy words are left to the model.
SKIP = {"paneer", "prawn", "prawns", "crab"}
WORDS = sorted((w for w in ALLERGEN_WORDS if w not in SKIP), key=len, reverse=True)
ALLERGEN = rf"(?:{'|'.join(WORDS)})"
LIST = rf"{ALLERGEN}(?:(?:\s*,\s*|\s+(?:and|or|aur)\s+){ALLERGEN})*"
ALLERGY_PATTERNS = (
    rf"(?<!not )(?:allergic to|allergy to|no|without|bina|avoid)\s+({LIST})\b",
    rf"\b({LIST})[\s-]+(?:free|allergy)\b",
    rf"\b({LIST})\s+(?:se\s+)?(?:allergy|nahi|nahin|mat)\b",
)

DIET_PATTERNS = (
    ("jain", r"(?<!not )\bjain\b"),
    ("veg", r"(?<!not )(?<!non )(?<!non-)\b(?:vegetarian|shakahari|pure veg|veg only|only veg)\b"),
    ("veg", r"\b(?:i am|i'm|im|main)\s+(?:a\s+)?veg\b"),
    ("eggetarian", r"(?<!not )\beggetarian\b"),
)


def extract(text: str) -> dict:
    text = text.lower().replace("’", "'")
    limits = [
        int(m) for pattern in LIMIT_PATTERNS for m in re.findall(pattern, text) if int(m) >= 50
    ]
    allergens: set[str] = set()
    for pattern in ALLERGY_PATTERNS:
        for matched in re.findall(pattern, text):
            for word in re.findall(rf"\b{ALLERGEN}\b", matched):
                allergens.update(ALLERGEN_WORDS[word])
    diets = [diet for diet, pattern in DIET_PATTERNS if re.search(pattern, text)]
    return {
        "max_total": min(limits, default=None),
        "exclude_allergens": sorted(allergens),
        "diet": strictest_diet(*diets).value if diets else None,
    }


def merge(old: dict | None, new: dict) -> dict:
    """Combine what was said earlier in the conversation with this message."""
    old = old or {}
    diets = [d for d in (old.get("diet"), new.get("diet")) if d]
    return {
        "max_total": tightest_total(old.get("max_total"), new.get("max_total")),
        "exclude_allergens": sorted(
            set(old.get("exclude_allergens") or []) | set(new.get("exclude_allergens") or [])
        ),
        "diet": strictest_diet(*diets).value if diets else None,
    }


def apply(tool: str, arguments: dict, said: dict, profile_budget: int | None) -> dict:
    """Add the user's own restrictions to a tool call the model made."""
    if tool not in ("add_to_cart", "search_restaurants"):
        return arguments
    merged = dict(arguments)
    avoid = set(merged.get("exclude_allergens") or []) | set(said.get("exclude_allergens") or [])
    if avoid:
        merged["exclude_allergens"] = sorted(avoid)
    if tool == "add_to_cart":
        limit = merged.get("max_total")
        # The profile budget only warns; do not let the model turn it into a hard limit.
        if limit == profile_budget and limit != said.get("max_total"):
            limit = None
        limit = tightest_total(limit, said.get("max_total"))
        merged.pop("max_total", None)
        if limit is not None:
            merged["max_total"] = limit
        diets = [d for d in (merged.get("diet"), said.get("diet")) if d]
        if diets:
            merged["diet"] = strictest_diet(*diets).value
    return merged
