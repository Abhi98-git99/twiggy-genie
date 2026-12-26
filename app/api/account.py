"""Sign up, log in, profile, MCP tokens and the eval token endpoint."""

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api import ratelimit
from app.api.deps import COOKIE, DB, WebUser
from app.config import settings
from app.db.models import McpToken, Profile, User, WebSession
from app.domain import accounts
from app.domain.security import token_hash
from app.domain.types import CITIES, Allergen, Diet, normalize_allergens, normalize_city

router = APIRouter(prefix="/api")


class Preferences(BaseModel):
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str

    @field_validator("city")
    @classmethod
    def known_city(cls, value: str) -> str:
        city = normalize_city(value)
        if city is None:
            raise ValueError(f"Unknown city. Allowed: {', '.join(CITIES)}.")
        return city

    @field_validator("allergens")
    @classmethod
    def known_allergens(cls, values: list[str]) -> list[str]:
        found, unknown = normalize_allergens(values)
        if unknown:
            raise ValueError(f"Unknown allergen {unknown}. Allowed: {', '.join(Allergen)}.")
        return sorted(found)


class EvalProfile(Preferences):
    budget: int | None = Field(None, ge=1, le=100_000)


class ProfileIn(Preferences):
    address_line: str = Field("", max_length=200)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    default_budget: int | None = Field(None, ge=1, le=100_000)


class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(min_length=8, max_length=200)


@router.post("/eval/token")
async def eval_token(body: EvalProfile, request: Request, db: DB):
    ratelimit.check(f"eval:{ratelimit.client_ip(request)}", settings.eval_tokens_per_minute)
    token = await accounts.create_eval_user(db, body.diet, body.allergens, body.city, body.budget)
    await db.commit()
    return {"token": token}


async def _sign_in(response: Response, db, user_id: int) -> dict:
    token = await accounts.create_session(db, user_id)
    await db.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(accounts.SESSION_TTL.total_seconds()),
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )
    return {"ok": True}


@router.post("/auth/signup")
async def signup(body: Credentials, request: Request, response: Response, db: DB):
    ratelimit.check(f"auth:{ratelimit.client_ip(request)}", 20)
    try:
        user_id = await accounts.create_user(db, body.email, body.password)
    except IntegrityError:
        user_id = None
    if user_id is None:
        raise HTTPException(409, "That email is already registered.")
    return await _sign_in(response, db, user_id)


@router.post("/auth/login")
async def login(body: Credentials, request: Request, response: Response, db: DB):
    ratelimit.check(f"auth:{ratelimit.client_ip(request)}", 20)
    user_id = await accounts.check_login(db, body.email, body.password)
    if user_id is None:
        raise HTTPException(401, "Wrong email or password.")
    return await _sign_in(response, db, user_id)


@router.post("/auth/logout")
async def logout(request: Request, response: Response, db: DB):
    token = request.cookies.get(COOKIE)
    if token and (session := await db.get(WebSession, token_hash(token))):
        await db.delete(session)
        await db.commit()
    response.delete_cookie(COOKIE)
    return {"ok": True}


def _profile_out(profile: Profile | None) -> dict | None:
    if profile is None:
        return None
    fields = ("diet", "allergens", "city", "address_line", "lat", "lng", "default_budget")
    return {name: getattr(profile, name) for name in fields}


@router.get("/me")
async def me(user_id: WebUser, db: DB):
    user = await db.get(User, user_id)
    return {
        "email": user.email,
        "profile": _profile_out(await db.get(Profile, user_id)),
        "options": {"cities": list(CITIES), "diets": list(Diet), "allergens": list(Allergen)},
    }


@router.put("/profile")
async def save_profile(body: ProfileIn, user_id: WebUser, db: DB):
    extra = body.model_dump(include={"address_line", "lat", "lng", "default_budget"})
    profile = accounts.build_profile(user_id, body.diet, body.allergens, body.city, **extra)
    profile = await db.merge(profile)
    await db.commit()
    return _profile_out(profile)


class TokenIn(BaseModel):
    label: str = Field("My assistant", min_length=1, max_length=60)


@router.get("/tokens")
async def list_tokens(user_id: WebUser, db: DB):
    rows = await db.scalars(
        select(McpToken)
        .where(
            McpToken.user_id == user_id,
            McpToken.revoked_at.is_(None),
            McpToken.expires_at > func.now(),
            McpToken.label != "genie",
        )
        .order_by(McpToken.id.desc())
    )
    return [
        {"id": t.id, "label": t.label, "created_at": t.created_at, "expires_at": t.expires_at}
        for t in rows
    ]


@router.post("/tokens")
async def create_token(body: TokenIn, user_id: WebUser, db: DB):
    token = await accounts.create_mcp_token(db, user_id, body.label)
    await db.commit()
    return {"token": token, "mcp_url": f"{settings.public_origin}/mcp"}


@router.delete("/tokens/{token_id}")
async def revoke_token(token_id: int, user_id: WebUser, db: DB):
    token = await db.scalar(
        select(McpToken).where(McpToken.id == token_id, McpToken.user_id == user_id)
    )
    if token is None:
        raise HTTPException(404, "No such token.")
    token.revoked_at = func.now()
    await db.commit()
    return {"ok": True}
