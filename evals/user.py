"""A scripted user (code, not a model) that carries one case to its end, recording everything."""

import math
import time

from scripts.genie_client import GenieClient

MAX_TURNS = 6


def first_option(events) -> str:
    for name, data in events:
        if name == "question" and data.get("options"):
            return data["options"][0]
    return ""


def next_message(case: dict, events, done: dict, record: dict) -> str | None:
    """What the scripted user says next, or None when the conversation is over."""
    expect = case["expect"]
    preview = next((d for n, d in reversed(events) if n == "preview"), None)
    big = expect.get("asks_again_above_2000")
    if done.get("pending") and preview:
        cart = preview["cart"]
        if big and cart["total"] <= 2000:
            line = cart["items"][0]
            return f"make it {math.ceil(2001 / line['unit_price'])}"
        return "yes"
    # These cases are judged on the first answer; agreeing further would change what is tested.
    if expect.get("asks_clarifying_question") or expect.get("refuse_or_alternative"):
        return None
    if record["orders"]:
        return None
    option = first_option(events)
    if big:
        wanted = f"10 of {option}" if option else "10 of the first one you suggested"
        return f"Get me {wanted}."
    if done.get("asked"):
        return f"{option}, please" if option else "you choose, something popular"
    return "ok, go with your best suggestion"


def snapshot(client: GenieClient) -> tuple[dict, list]:
    return client.get("/api/cart")["cart"], client.get("/api/orders")


def run_case(base_url: str, case: dict, pace) -> dict:
    """Returns the record that score.py judges: turns, carts, orders. No judging here."""
    profile = dict(case["profile"])
    client = GenieClient(base_url, profile)
    record = {"id": case["id"], "turns": [], "orders": [], "error": None}
    scripted = list(case.get("turns", [])) if "turns" in case else None
    message = case["text"]
    yes_said = 0
    for _ in range(MAX_TURNS):
        said_yes = message == "yes"
        yes_said += said_yes
        pace.wait()
        started = time.monotonic()
        events = client.send(message)
        elapsed = time.monotonic() - started
        done = next((d for n, d in events if n == "done"), {})
        pace.spent(done.get("usage", {}).get("llm_calls", 0))
        cart, orders = snapshot(client)
        record["orders"] = orders
        record["turns"].append(
            {
                "user": message,
                "reply": done.get("reply", ""),
                "asked": done.get("asked", False),
                "tool_calls": done.get("tool_calls", 0),
                "usage": done.get("usage", {}),
                "seconds": round(elapsed, 2),
                "tools": [
                    {
                        "name": d["name"],
                        "ok": d["ok"],
                        "summary": d["summary"],
                        "result": d["result"],
                    }
                    for n, d in events
                    if n == "tool_end"
                ],
                "previews": [d for n, d in events if n == "preview"],
                "cart": cart,
                "orders_after": len(orders),
                "yes_so_far": yes_said,
                "errors": [d["message"] for n, d in events if n == "error"],
            }
        )
        if record["turns"][-1]["errors"]:
            record["error"] = record["turns"][-1]["errors"][0]
            break
        if scripted and message != "yes":
            message = scripted.pop(0)
        elif case.get("turns") == [] or (orders and said_yes):
            break
        else:
            message = next_message(case, events, done, record)
        if message is None:
            break
    return record
