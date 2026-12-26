"""The whole turn with a scripted model, over the real /mcp of a running server.

The scripted model stands in for a fully compromised one: code must still hold the line.
"""

import json
from urllib.parse import urlsplit

import pytest

from app.agent.chat import run_turn
from app.agent.llm import Reply
from app.config import settings
from app.db.engine import engine
from app.domain.accounts import mcp_token_user
from tests.server import Api


def tool(name: str, **arguments) -> Reply:
    function = {"name": name, "arguments": json.dumps(arguments)}
    return Reply(tool_calls=[{"id": f"c-{name}", "type": "function", "function": function}])


class FakeLLM:
    def __init__(self, *replies: Reply):
        self.replies = list(replies)
        self.offered: list[set[str]] = []
        self.seen: list[list[dict]] = []

    async def stream(self, messages, tools):
        self.offered.append({t["function"]["name"] for t in tools})
        self.seen.append(list(messages))
        reply = self.replies.pop(0) if self.replies else Reply(text="Done.")
        if reply.text:
            yield reply.text
        yield reply


@pytest.fixture
async def shopper(server, monkeypatch):
    from app.db.engine import Session

    monkeypatch.setattr(settings, "port", urlsplit(server).port)
    api = Api(server, diet="veg", allergens=["peanut"])
    async with Session() as db:
        user_id = await mcp_token_user(db, api.token)
    conversation = {"id": None}

    async def say(message: str, *replies: Reply, confirm: bool = False):
        llm, events = FakeLLM(*replies), []
        await run_turn(
            user_id,
            conversation["id"],
            message,
            confirm,
            lambda name, data: events.append((name, data)),
            llm,
        )
        done = events[-1][1]
        conversation["id"] = done["conversation_id"]
        assert not [d for n, d in events if n == "error"], "turn failed"
        return llm, events, done

    say.api = api
    yield say
    await engine.dispose()


ADD_AND_PREVIEW = (tool("add_to_cart", dish_id="D0001"), tool("preview_order"))


async def test_model_never_gets_place_order_and_code_places_on_yes(shopper):
    llm, events, done = await shopper("a masala dosa", *ADD_AND_PREVIEW)
    assert all("place_order" not in offered for offered in llm.offered)
    assert done["pending"] and "Reply 'yes'" in done["reply"]
    assert shopper.api.orders() == []

    llm, events, done = await shopper("yes")
    assert llm.offered == []  # no model call at all
    assert len(shopper.api.orders()) == 1 and not done["pending"]


async def test_a_model_that_tries_place_order_is_refused(shopper):
    await shopper(
        "a masala dosa",
        tool("add_to_cart", dish_id="D0001"),
        tool("place_order", confirmation_id="guess"),
    )
    assert shopper.api.orders() == []


async def test_yes_with_an_edit_does_not_order(shopper):
    await shopper("a masala dosa", *ADD_AND_PREVIEW)
    llm, _, done = await shopper("yes but make it two")
    assert llm.offered and not done["pending"]
    await shopper("yes")  # the old preview was withdrawn
    assert shopper.api.orders() == []


async def test_confirm_button_and_second_confirmation(shopper):
    await shopper(
        "six dosas", tool("add_to_cart", dish_id="D0001", quantity=6), tool("preview_order")
    )
    _, _, done = await shopper("", confirm=True)
    assert done["pending"] and "second confirmation" in done["reply"]
    assert shopper.api.orders() == []
    await shopper("yes")
    assert shopper.api.orders()[0]["total"] == 2058


async def test_code_applies_what_the_user_said(shopper):
    """The model forgets the limit and the allergy; the cart still enforces both."""
    _, events, _ = await shopper("a dosa under 300, no nuts", tool("add_to_cart", dish_id="D0001"))
    result = next(d for n, d in events if n == "tool_end")["result"]
    assert result["error_code"] == "OVER_MAX_TOTAL"
    assert result["cart"]["constraints"]["allergens"] == ["peanut", "tree_nut"]


async def test_never_two_questions_in_a_row(shopper):
    llm, _, done = await shopper("something nice", tool("ask_user", question="Sweet or spicy?"))
    assert done["asked"] and "Sweet or spicy?" in done["reply"]
    llm, _, _ = await shopper("hmm")
    assert "ask_user" not in llm.offered[0]


async def test_cancel_tool_only_when_the_user_mentions_it(shopper):
    llm, _, _ = await shopper("a masala dosa")
    assert "cancel_order" not in llm.offered[0]
    llm, _, _ = await shopper("please cancel my order")
    assert "cancel_order" in llm.offered[0]
