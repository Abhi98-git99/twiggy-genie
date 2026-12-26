"""Helpers that talk to a real running server, the way an outside client would."""

import json
from contextlib import asynccontextmanager

import httpx
import httpx2
import psycopg
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


class Api:
    """A fresh eval user calling the REST API with its bearer token."""

    def __init__(self, base_url: str, **profile):
        self.base_url = base_url
        profile.setdefault("diet", "nonveg")
        profile.setdefault("city", "Bengaluru")
        response = httpx.post(f"{base_url}/api/eval/token", json=profile, timeout=30)
        response.raise_for_status()
        self.token = response.json()["token"]
        self.http = httpx.Client(
            base_url=base_url, headers={"Authorization": f"Bearer {self.token}"}, timeout=30
        )

    def add(self, dish_id: str, quantity: int = 1, **extra) -> dict:
        body = {"dish_id": dish_id, "quantity": quantity, **extra}
        return self.http.post("/api/cart/items", json=body).json()

    def preview(self) -> dict:
        return self.http.post("/api/checkout/preview").json()

    def place(self, confirmation_id: str) -> dict:
        body = {"confirmation_id": confirmation_id}
        return self.http.post("/api/checkout/place", json=body).json()

    def orders(self) -> list[dict]:
        return self.http.get("/api/orders").json()


@asynccontextmanager
async def mcp_session(base_url: str, token: str):
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
        async with streamable_http_client(f"{base_url}/mcp", http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                yield session


async def call(session: ClientSession, tool: str, **arguments) -> dict:
    result = await session.call_tool(tool, arguments)
    assert not result.is_error, result.content
    return result.structured_content or json.loads(result.content[0].text)


def sql(dsn: str, statement: str, *params) -> None:
    """Used only to move time: expire a confirmation or age an order."""
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(statement, params)
