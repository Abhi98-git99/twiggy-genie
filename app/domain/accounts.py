"""Users, profiles, web sessions and MCP tokens."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import McpToken, Profile, User, WebSession
from app.domain.security import hash_password, new_token, token_hash, verify_password
from app.domain.types import CITIES

SESSION_TTL = timedelta(days=14)
MCP_TOKEN_TTL = timedelta(days=30)


def build_profile(user_id: int, diet: str, allergens: list[str], city: str, **extra) -> Profile:
    """No coordinates given means the city centre."""
    lat, lng = CITIES[city]
    return Profile(
        user_id=user_id,
        diet=diet,
        allergens=sorted(allergens),
        city=city,
        address_line=extra.get("address_line") or f"City centre, {city}",
        lat=extra.get("lat") or lat,
        lng=extra.get("lng") or lng,
        default_budget=extra.get("default_budget"),
    )


async def create_user(db: AsyncSession, email: str, password: str) -> int | None:
    """None if the email is taken."""
    if await db.scalar(select(User.id).where(User.email == email.lower())):
        return None
    user = User(email=email.lower(), password_hash=hash_password(password))
    db.add(user)
    await db.flush()
    return user.id


async def check_login(db: AsyncSession, email: str, password: str) -> int | None:
    user = await db.scalar(select(User).where(User.email == email.lower()))
    if user is None or not user.password_hash:
        hash_password(password)  # same work either way, so timing does not reveal accounts
        return None
    return user.id if verify_password(user.password_hash, password) else None


async def create_session(db: AsyncSession, user_id: int) -> str:
    token = new_token()
    db.add(
        WebSession(
            token_hash=token_hash(token),
            user_id=user_id,
            expires_at=datetime.now(UTC) + SESSION_TTL,
        )
    )
    return token


async def session_user(db: AsyncSession, token: str) -> int | None:
    return await db.scalar(
        select(WebSession.user_id).where(
            WebSession.token_hash == token_hash(token), WebSession.expires_at > func.now()
        )
    )


async def create_mcp_token(
    db: AsyncSession, user_id: int, label: str, ttl: timedelta = MCP_TOKEN_TTL
) -> str:
    token = new_token()
    db.add(
        McpToken(
            user_id=user_id,
            token_hash=token_hash(token),
            label=label,
            expires_at=datetime.now(UTC) + ttl,
        )
    )
    return token


async def mcp_token_user(db: AsyncSession, token: str) -> int | None:
    return await db.scalar(
        select(McpToken.user_id).where(
            McpToken.token_hash == token_hash(token),
            McpToken.revoked_at.is_(None),
            McpToken.expires_at > func.now(),
        )
    )


async def create_eval_user(
    db: AsyncSession, diet: str, allergens: list[str], city: str, budget: int | None
) -> str:
    """A fresh user with no email or password; only the returned bearer token works."""
    user = User(is_eval=True)
    db.add(user)
    await db.flush()
    db.add(build_profile(user.id, diet, allergens, city, default_budget=budget))
    return await create_mcp_token(db, user.id, "eval")
