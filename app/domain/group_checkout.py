"""Preview and place a group order. The same promise as a normal order: nothing is placed
without a confirmation id for exactly these dishes, this total and this address."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import GroupOrder, Order, OrderEvent, OrderItem
from app.domain import groups, guards
from app.domain.catalogue import Catalogue
from app.domain.checkout import CONFIRMATION_TTL, address_hash
from app.domain.eta import eta_minutes
from app.domain.security import new_token, token_hash
from app.domain.services import get_profile
from app.domain.types import ErrorCode


async def _checked(db: AsyncSession, catalogue: Catalogue, group: GroupOrder):
    """Every line against its own member's rules, plus the restaurant. Returns dish totals."""
    rows = await groups.lines(db, group)
    if not rows:
        raise groups.refused("Nobody has added anything yet.", ErrorCode.CART_EMPTY)
    restaurant = catalogue.restaurants[group.restaurant_id]
    totals: dict[str, int] = {}
    for member, item in rows:
        dish = catalogue.dishes[item.dish_id]
        rules = await groups.rules_of(db, group, member)
        problems = guards.check_dish(dish, restaurant, rules)
        if problems:
            raise groups.refused(f"{member.name}: {problems[0].message}", problems[0].code)
        totals[dish.id] = totals.get(dish.id, 0) + item.quantity
    items = [(catalogue.dishes[d], q) for d, q in sorted(totals.items())]
    return items, restaurant, guards.cart_total(items)


async def _host_group(db: AsyncSession, code: str, user_id: int) -> GroupOrder:
    group = await groups.find(db, code, lock=True)
    if group.host_id != user_id:
        raise groups.GroupError(403, ErrorCode.NOT_FOUND, "Only the host can order.")
    groups.require_open(group)
    return group


def _issue(group: GroupOrder, total: int, address: str, stage: int) -> str:
    token = new_token()
    group.confirm_hash = token_hash(token)
    group.confirm_version, group.confirm_total = group.version, total
    group.confirm_address, group.confirm_stage = address, stage
    group.confirm_expires = datetime.now(UTC) + CONFIRMATION_TTL
    return token


async def preview(db: AsyncSession, catalogue: Catalogue, code: str, user_id: int) -> dict:
    group = await _host_group(db, code, user_id)
    profile = await get_profile(db, user_id)
    items, restaurant, total = await _checked(db, catalogue, group)
    token = _issue(group, total, address_hash(profile), stage=1)
    await db.commit()
    return {
        "confirmation_id": token,
        "total": total,
        "address": profile.address_line,
        "eta_minutes": eta_minutes([d for d, _ in items], restaurant, profile.lat, profile.lng),
        "requires_second_confirmation": guards.needs_second_confirmation(total),
        "warnings": guards.budget_warnings(total, profile.default_budget),
    }


async def place(
    db: AsyncSession, catalogue: Catalogue, code: str, user_id: int, confirmation_id: str
) -> dict:
    group = await _host_group(db, code, user_id)  # row lock: parallel calls wait here
    profile = await get_profile(db, user_id)
    if group.confirm_hash != token_hash(confirmation_id):
        raise groups.refused("Unknown confirmation. Review again.", ErrorCode.CONFIRMATION_INVALID)
    stage, group.confirm_hash = group.confirm_stage, None  # single use

    async def refuse(error: groups.GroupError):
        await db.commit()  # the confirmation stays spent
        raise error

    if group.confirm_expires <= datetime.now(UTC):
        await refuse(groups.refused("Expired. Review again.", ErrorCode.CONFIRMATION_EXPIRED))
    items, restaurant, total = await _checked(db, catalogue, group)
    if (
        group.version != group.confirm_version
        or total != group.confirm_total
        or address_hash(profile) != group.confirm_address
    ):
        await refuse(groups.refused("The order changed. Review again.", ErrorCode.CART_CHANGED))
    if guards.needs_second_confirmation(total) and stage < 2:
        token = _issue(group, total, address_hash(profile), stage=2)
        await db.commit()
        return {"placed": False, "confirmation_id": token, "total": total}

    now = datetime.now(UTC)
    order = Order(
        user_id=user_id,
        restaurant_id=restaurant.id,
        status="PLACED",
        total=total,
        address=profile.address_line,
        eta_minutes=eta_minutes([d for d, _ in items], restaurant, profile.lat, profile.lng),
        placed_at=now,
    )
    db.add(order)
    await db.flush()
    db.add_all(
        OrderItem(order_id=order.id, dish_id=d.id, name=d.name, unit_price=d.price, quantity=q)
        for d, q in items
    )
    db.add(OrderEvent(order_id=order.id, status="PLACED", at=now))
    group.status, group.order_id = "PLACED", order.id
    await db.commit()
    return {"placed": True, "order_id": order.id, "total": total}
