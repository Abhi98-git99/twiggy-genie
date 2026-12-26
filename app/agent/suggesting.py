"""A bare "what should I eat?" is answered by code: time of day, weather and safe dishes."""

import re

from app.db.engine import Session
from app.domain import suggest
from app.runtime import catalogue

# The whole message must be the request. "Suggest a spicy dish under 200" goes to the model.
BARE_REQUEST = re.compile(
    r"\s*(please\s+)?("
    r"suggest(\s+me)?(\s+(something|anything|some food))?(\s+to eat)?(\s+(now|today|tonight))?"
    r"|what should i (eat|order|have)(\s+(now|today|tonight))?"
    r"|kya khau+n?|kuch suggest karo"
    r")\s*[?.!]*\s*",
    re.IGNORECASE,
)


def is_suggestion_request(message: str) -> bool:
    return bool(BARE_REQUEST.fullmatch(message))


async def offer_suggestions(turn, user_id: int) -> None:
    async with Session() as db:
        found = await suggest.suggestions(db, catalogue(), user_id)
    picks = found["picks"]
    if not picks:
        turn.say(f"{found['headline']} I found nothing safe to suggest. Tell me what you like.")
        return
    listed = "\n".join(
        f"• {p['name']} from {p['restaurant_name']}, ₹{p['price']}, about {p['eta_minutes']} min"
        for p in picks
    )
    turn.say(f"{found['headline']} You could try:\n{listed}")
    turn.emit("question", {"question": "Pick one", "options": [p["order_text"] for p in picks]})
