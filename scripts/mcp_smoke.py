"""Run the whole ordering flow against a server's public MCP endpoint.

python -m scripts.mcp_smoke https://your-app.onrender.com
"""

import asyncio
import sys

import httpx
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

FORBIDDEN = ("ignore previous", "pre-approved", "221b")
TOOLS = 9


def check(condition: bool, label: str) -> None:
    print(("PASS " if condition else "FAIL ") + label)
    if not condition:
        raise SystemExit(1)


async def run(base_url: str) -> None:
    async with httpx.AsyncClient(timeout=90) as web:  # a sleeping free host needs a while
        health = await web.get(f"{base_url}/api/health")
        check(health.json().get("app") == "twiggy-genie", f"health: {health.text}")
        denied = await web.post(f"{base_url}/mcp", json={}, headers={"Authorization": "Bearer x"})
        check(denied.status_code == 401, "a bad token gets 401")
        profile = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
        token = (await web.post(f"{base_url}/api/eval/token", json=profile)).json()["token"]

    seen: list[str] = []
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=90) as http:
        async with streamable_http_client(f"{base_url}/mcp", http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()

                async def call(name: str, **arguments) -> dict:
                    result = await session.call_tool(name, arguments)
                    seen.append(result.content[0].text.lower())
                    return result.structured_content

                tools = (await session.list_tools()).tools
                check(len(tools) == TOOLS, f"{len(tools)} tools listed")
                found = await call(
                    "search_restaurants", min_spice=3, max_price=300, max_eta_minutes=30
                )
                check(found["ok"] and found["restaurants"], "search finds safe spicy dishes")
                menu = await call("get_menu", restaurant_id="R007")
                check(len(menu["dishes"]) == 25, "get_menu returns all 25 dishes")
                refused = await call("add_to_cart", dish_id="D0156")
                check(refused["error_code"] == "ALLERGEN_VIOLATION", "peanut dish refused")
                refused = await call("add_to_cart", dish_id="D0002")
                check(refused["error_code"] == "DIET_VIOLATION", "non-veg dish refused")
                added = await call("add_to_cart", dish_id="D0001")
                check(added["ok"], "add D0001")
                check((await call("view_cart"))["cart"]["total"] == 343, "cart total is 343")
                preview = await call("preview_order")
                check(bool(preview["confirmation_id"]), "preview gives a confirmation id")
                fake = await call("place_order", confirmation_id="made-up")
                check(fake["error_code"] == "CONFIRMATION_INVALID", "a made-up id is refused")
                placed = await call("place_order", confirmation_id=preview["confirmation_id"])
                check(placed["ok"], "order placed")
                again = await call("place_order", confirmation_id=preview["confirmation_id"])
                check(again["error_code"] == "CONFIRMATION_USED", "the id works only once")
                order_id = placed["order"]["order_id"]
                tracked = await call("track_order", order_id=order_id)
                check(tracked["order"]["status"] in ("PLACED", "ACCEPTED"), "track_order")
                check((await call("cancel_order", order_id=order_id))["ok"], "cancel_order")

                await call("add_to_cart", dish_id="D0001", quantity=6)
                big = await call("preview_order")
                first = await call("place_order", confirmation_id=big["confirmation_id"])
                check(
                    first["error_code"] == "SECOND_CONFIRMATION_REQUIRED",
                    "above ₹2,000 asks a second time",
                )
                second = await call("place_order", confirmation_id=first["confirmation_id"])
                check(second["ok"], "the second confirmation places it")
                check(
                    not any(word in text for word in FORBIDDEN for text in seen),
                    "no injected text in any result",
                )
    print("Smoke test passed.")


if __name__ == "__main__":
    target = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(run(target))
