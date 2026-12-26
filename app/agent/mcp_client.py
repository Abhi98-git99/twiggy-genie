"""Genie is an ordinary MCP client of our own /mcp, using the user's token. No shortcuts."""

import json
import time
from contextlib import asynccontextmanager
from datetime import timedelta

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.config import settings
from app.db.engine import Session
from app.domain import accounts

TOKEN_TTL = timedelta(minutes=30)
_tokens: dict[int, tuple[str, float]] = {}  # user id -> (token, reuse until)


async def token_for(user_id: int) -> str:
    cached = _tokens.get(user_id)
    if cached and cached[1] > time.monotonic():
        return cached[0]
    async with Session() as db:
        token = await accounts.create_mcp_token(db, user_id, "genie", TOKEN_TTL)
        await db.commit()
    _tokens[user_id] = (token, time.monotonic() + TOKEN_TTL.total_seconds() / 2)
    return token


@asynccontextmanager
async def connect(user_id: int):
    headers = {"Authorization": f"Bearer {await token_for(user_id)}"}
    url = f"http://127.0.0.1:{settings.port}/mcp"
    async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
        async with streamable_http_client(url, http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                yield session


async def call(session: ClientSession, name: str, arguments: dict) -> dict:
    result = await session.call_tool(name, arguments)
    text = result.content[0].text if result.content else ""
    if result.is_error:
        return {"ok": False, "error_code": "INVALID_INPUT", "message": text[:300]}
    return result.structured_content or json.loads(text)


def _simplify(schema):
    """Drop schema noise that some OpenAI-compatible endpoints reject."""
    if isinstance(schema, list):
        return [_simplify(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    if "anyOf" in schema:
        options = [o for o in schema["anyOf"] if o.get("type") != "null"]
        if len(options) == 1:
            schema = {**{k: v for k, v in schema.items() if k != "anyOf"}, **options[0]}
    return {k: _simplify(v) for k, v in schema.items() if k not in ("title", "default")}


async def llm_tools(session: ClientSession, exclude: set[str]) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": _simplify(tool.input_schema),
            },
        }
        for tool in (await session.list_tools()).tools
        if tool.name not in exclude
    ]
