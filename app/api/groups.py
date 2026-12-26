"""Group order and suggestion routes. Friends need no account: a link and a member key."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, Field

from app.api import ratelimit
from app.api.deps import COOKIE, DB, AnyUser, WebUser
from app.domain import accounts, group_checkout, groups, suggest, weather
from app.runtime import catalogue

router = APIRouter(prefix="/api")


async def optional_user(request: Request, db: DB) -> int | None:
    token = request.cookies.get(COOKIE)
    return await accounts.session_user(db, token) if token else None


MaybeUser = Annotated[int | None, Depends(optional_user)]
MemberKey = Annotated[str | None, Header(alias="X-Member-Key", max_length=100)]


def limit(request: Request, name: str, per_minute: int) -> None:
    ratelimit.check(f"group-{name}:{ratelimit.client_ip(request)}", per_minute)


class NewGroup(BaseModel):
    restaurant_id: str = Field(max_length=10)


class Join(BaseModel):
    name: str = Field(min_length=1, max_length=30)
    diet: str = Field(max_length=12)
    allergens: list[str] = Field(default_factory=list, max_length=10)


class Quantity(BaseModel):
    quantity: int = Field(ge=0, le=50)


class Place(BaseModel):
    confirmation_id: str = Field(max_length=100)


@router.get("/suggestions")
async def suggestions(
    user_id: AnyUser,
    db: DB,
    temperature: float | None = Query(None, ge=-20, le=55),
    weather_code: int | None = Query(None, ge=0, le=99),
):
    reported = None
    if temperature is not None and weather_code is not None:
        condition = weather.condition_for(weather_code, temperature)
        reported = weather.Weather(temperature, condition)
    return await suggest.suggestions(db, catalogue(), user_id, reported=reported)


@router.post("/groups")
async def create(body: NewGroup, request: Request, user_id: WebUser, db: DB):
    limit(request, "create", 10)
    return {"code": await groups.create(db, catalogue(), user_id, body.restaurant_id)}


@router.get("/groups/{code}")
async def view(code: str, request: Request, user: MaybeUser, db: DB, key: MemberKey = None):
    limit(request, "view", 240)  # friends on one network share an address, and the page polls
    return await groups.view(db, catalogue(), code, user, key)


@router.get("/groups/{code}/menu")
async def menu(code: str, request: Request, user: MaybeUser, db: DB, key: MemberKey = None):
    limit(request, "menu", 120)
    return await groups.menu(db, catalogue(), code, user, key)


@router.post("/groups/{code}/join")
async def join(code: str, body: Join, request: Request, db: DB):
    limit(request, "join", 20)
    return await groups.join(db, code, body.name, body.diet, body.allergens)


@router.put("/groups/{code}/items/{dish_id}")
async def set_item(
    code: str,
    dish_id: str,
    body: Quantity,
    request: Request,
    user: MaybeUser,
    db: DB,
    key: MemberKey = None,
):
    limit(request, "items", 120)
    await groups.set_item(db, catalogue(), code, user, key, dish_id, body.quantity)
    return await groups.view(db, catalogue(), code, user, key)


@router.post("/groups/{code}/preview")
async def preview(code: str, user_id: WebUser, db: DB):
    return await group_checkout.preview(db, catalogue(), code, user_id)


@router.post("/groups/{code}/place")
async def place(code: str, body: Place, user_id: WebUser, db: DB):
    return await group_checkout.place(db, catalogue(), code, user_id, body.confirmation_id)
