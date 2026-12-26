"""Who is calling, and a database session per request."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.engine import Session
from app.domain import accounts

COOKIE = "genie_session"


async def get_db():
    async with Session() as db:
        yield db


DB = Annotated[AsyncSession, Depends(get_db)]


async def web_user(request: Request, db: DB) -> int:
    """Signed-in browser only. Used for anything that changes the profile or tokens."""
    token = request.cookies.get(COOKIE)
    user_id = await accounts.session_user(db, token) if token else None
    if user_id is None:
        raise HTTPException(401, "Please log in.")
    return user_id


async def any_user(request: Request, db: DB) -> int:
    """Browser cookie or MCP bearer token. Used for ordering and chat, never for the profile."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token:
        user_id = await accounts.mcp_token_user(db, token)
        if user_id is None:
            raise HTTPException(401, "Invalid or expired token.")
        return user_id
    return await web_user(request, db)


WebUser = Annotated[int, Depends(web_user)]
AnyUser = Annotated[int, Depends(any_user)]
