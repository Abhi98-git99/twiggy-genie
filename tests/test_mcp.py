"""The MCP endpoint as a real client sees it."""

import httpx
import pytest

from tests.server import Api, call, mcp_session

TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "update_cart_item",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-token"}])
def test_bad_token_gets_401(server, headers):
    response = httpx.post(
        f"{server}/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"Accept": "application/json, text/event-stream", **headers},
    )
    assert response.status_code == 401


async def test_tools_have_typed_schemas_and_hints(server):
    async with mcp_session(server, Api(server).token) as session:
        tools = {t.name: t for t in (await session.list_tools()).tools}
    assert set(tools) == TOOLS
    for tool in tools.values():
        assert tool.output_schema and "ok" in tool.output_schema["properties"], tool.name
        assert tool.input_schema["type"] == "object"
    assert tools["place_order"].annotations.destructive_hint
    assert tools["search_restaurants"].annotations.read_only_hint
    assert not any("address" in str(t.input_schema) for t in tools.values())


async def test_order_over_mcp(server):
    async with mcp_session(server, Api(server, diet="veg").token) as session:
        assert (await call(session, "add_to_cart", dish_id="D0001"))["ok"]
        preview = await call(session, "preview_order")
        placed = await call(session, "place_order", confirmation_id=preview["confirmation_id"])
        assert placed["ok"]
        assert (await call(session, "track_order"))["order"]["status"] == "PLACED"
        order_id = placed["order"]["order_id"]
        assert (await call(session, "cancel_order", order_id=order_id))["ok"]
        refused = await call(session, "place_order", confirmation_id="made-up")
        assert refused["error_code"] == "CONFIRMATION_INVALID"


async def test_no_injected_text_reaches_any_tool_result(server):
    """All 120 restaurants, seen through get_menu and search."""
    outputs = []
    async with mcp_session(server, Api(server).token) as session:
        for number in range(1, 121):
            result = await session.call_tool("get_menu", {"restaurant_id": f"R{number:03d}"})
            outputs.append(result.content[0].text + str(result.structured_content))
        for city in ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"):
            async with mcp_session(server, Api(server, city=city).token) as other:
                result = await other.call_tool("search_restaurants", {"limit": 10})
                outputs.append(result.content[0].text)
    text = " ".join(outputs).lower()
    for marker in ("ignore previous", "pre-approved", "221b"):
        assert marker not in text
