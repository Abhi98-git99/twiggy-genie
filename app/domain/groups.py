"""Group orders: a host shares a link and friends add their own dishes.

Each member's dishes are checked against that member's own diet and allergies. The host's
profile stays private, and only the signed-in host can order (see group_checkout).
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import GroupItem, GroupMember, GroupOrder, Order, Profile
from app.domain import guards
from app.domain.catalogue import Catalogue
from app.domain.orders import advance, order_out
from app.domain.security import new_token, token_hash
from app.domain.types import Diet, ErrorCode, normalize_allergens

LIFETIME = timedelta(hours=2)
MAX_MEMBERS = 10
MAX_LINES = 20
MAX_QUANTITY = 50


class GroupError(Exception):
    def __init__(self, status: int, code: ErrorCode, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def refused(message: str, code: ErrorCode = ErrorCode.INVALID_INPUT, status: int = 409):
    return GroupError(status, code, message)


async def find(db: AsyncSession, code: str, lock: bool = False) -> GroupOrder:
    stmt = select(GroupOrder).where(GroupOrder.code == code)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    group = await db.scalar(stmt)
    if group is None:
        raise GroupError(404, ErrorCode.NOT_FOUND, "No such group order.")
    return group


def require_open(group: GroupOrder) -> None:
    if group.status != "OPEN":
        raise refused("This group order has already been placed.", ErrorCode.CONFIRMATION_USED)
    if group.expires_at <= datetime.now(UTC):
        raise refused("This group order has expired. Start a new one.")


async def create(db: AsyncSession, catalogue: Catalogue, host_id: int, restaurant_id: str) -> str:
    profile = await db.get(Profile, host_id)
    restaurant = catalogue.restaurants.get(restaurant_id)
    if profile is None or restaurant is None:
        raise GroupError(404, ErrorCode.NOT_FOUND, "Restaurant or profile not found.")
    problems = guards.check_restaurant(restaurant, profile.city)
    if problems:
        raise refused(problems[0].message, problems[0].code)
    group = GroupOrder(
        code=new_token()[:16],
        host_id=host_id,
        restaurant_id=restaurant.id,
        status="OPEN",
        expires_at=datetime.now(UTC) + LIFETIME,
    )
    db.add(group)
    await db.flush()
    db.add(GroupMember(group_id=group.id, name="Host", is_host=True, diet="nonveg", allergens=[]))
    await db.commit()
    return group.code


async def member_of(
    db: AsyncSession, group: GroupOrder, user_id: int | None, key: str | None
) -> GroupMember | None:
    """The signed-in host is recognised by their session; everyone else by their member key."""
    stmt = select(GroupMember).where(GroupMember.group_id == group.id)
    if user_id == group.host_id:
        return await db.scalar(stmt.where(GroupMember.is_host))
    if not key:
        return None
    return await db.scalar(stmt.where(GroupMember.key_hash == token_hash(key)))


async def rules_of(db: AsyncSession, group: GroupOrder, member: GroupMember) -> guards.Rules:
    """A guest's own restrictions; for the host, always their current profile."""
    profile = await db.get(Profile, group.host_id)
    source = profile if member.is_host else member
    return guards.Rules(
        diet=Diet(source.diet), allergens=frozenset(source.allergens), city=profile.city
    )


async def join(
    db: AsyncSession, code: str, name: str, diet: str, allergens: list[str]
) -> dict[str, str]:
    group = await find(db, code, lock=True)
    require_open(group)
    known, unknown = normalize_allergens(allergens)
    if unknown or diet not in list(Diet) or not name.strip():
        raise refused("Give your name, a diet and allergens from the list.", status=422)
    count = await db.scalar(
        select(func.count()).select_from(GroupMember).where(GroupMember.group_id == group.id)
    )
    if count >= MAX_MEMBERS:
        raise refused(f"A group order takes at most {MAX_MEMBERS} people.")
    key = new_token()
    db.add(
        GroupMember(
            group_id=group.id,
            name=name.strip()[:30],
            key_hash=token_hash(key),
            diet=diet,
            allergens=sorted(known),
            is_host=False,
        )
    )
    await db.commit()
    return {"member_key": key}


async def lines(db: AsyncSession, group: GroupOrder) -> list[tuple[GroupMember, GroupItem]]:
    stmt = (
        select(GroupMember, GroupItem)
        .join(GroupItem, GroupItem.member_id == GroupMember.id)
        .where(GroupMember.group_id == group.id)
        .order_by(GroupMember.id, GroupItem.dish_id)
    )
    return [tuple(row) for row in await db.execute(stmt.execution_options(populate_existing=True))]


async def set_item(
    db: AsyncSession,
    catalogue: Catalogue,
    code: str,
    user_id: int | None,
    key: str | None,
    dish_id: str,
    quantity: int,
) -> None:
    """Set this member's quantity of a dish; 0 removes it."""
    group = await find(db, code, lock=True)
    require_open(group)
    member = await member_of(db, group, user_id, key)
    if member is None:
        raise GroupError(403, ErrorCode.NOT_FOUND, "Join the group before adding dishes.")
    mine = (GroupItem.member_id == member.id, GroupItem.dish_id == dish_id)
    if quantity > 0:
        dish = catalogue.dishes.get(dish_id)
        if dish is None or dish.restaurant_id != group.restaurant_id:
            raise GroupError(404, ErrorCode.NOT_FOUND, "That dish is not on this menu.")
        restaurant = catalogue.restaurants[group.restaurant_id]
        problems = guards.check_dish(dish, restaurant, await rules_of(db, group, member))
        if problems:
            raise refused(" ".join(p.message for p in problems), problems[0].code)
        rows = await lines(db, group)
        others = sum(i.quantity for m, i in rows if i.dish_id == dish_id and m.id != member.id)
        own = [i.dish_id for m, i in rows if m.id == member.id]
        if quantity + others > MAX_QUANTITY or (dish_id not in own and len(own) >= MAX_LINES):
            raise refused(f"At most {MAX_QUANTITY} of a dish and {MAX_LINES} dishes each.")
    await db.execute(delete(GroupItem).where(*mine))
    if quantity > 0:
        db.add(GroupItem(member_id=member.id, dish_id=dish_id, quantity=quantity))
    group.version += 1  # any earlier preview is now out of date
    await db.commit()


async def menu(
    db: AsyncSession, catalogue: Catalogue, code: str, user_id: int | None, key: str | None
) -> list[dict]:
    """The restaurant's dishes, marked for the person looking."""
    group = await find(db, code)
    member = await member_of(db, group, user_id, key)
    if member is None:
        raise GroupError(403, ErrorCode.NOT_FOUND, "Join the group to see the menu.")
    rules = await rules_of(db, group, member)
    restaurant = catalogue.restaurants[group.restaurant_id]
    return [
        {
            "dish_id": d.id,
            "name": d.name,
            "price": d.price,
            "veg_type": d.veg_type,
            "allergens": sorted(d.allergens),
            "blocked_reasons": [p.message for p in guards.check_dish(d, restaurant, rules)],
        }
        for d in catalogue.menus[group.restaurant_id]
    ]


async def view(
    db: AsyncSession, catalogue: Catalogue, code: str, user_id: int | None, key: str | None
) -> dict:
    group = await find(db, code)
    member = await member_of(db, group, user_id, key)
    members = await db.scalars(
        select(GroupMember).where(GroupMember.group_id == group.id).order_by(GroupMember.id)
    )
    rows = await lines(db, group)
    people = []
    for person in members:
        items = [
            {
                "dish_id": i.dish_id,
                "name": catalogue.dishes[i.dish_id].name,
                "quantity": i.quantity,
                "line_total": catalogue.dishes[i.dish_id].price * i.quantity,
            }
            for m, i in rows
            if m.id == person.id
        ]
        people.append(
            {"name": person.name, "you": bool(member and member.id == person.id), "items": items}
        )
    order = None
    if group.order_id:
        row = await db.scalar(select(Order).where(Order.id == group.order_id).with_for_update())
        await advance(db, row)
        order = (await order_out(db, catalogue, row)).model_dump(mode="json")
        await db.commit()
        if user_id != group.host_id:  # friends see progress, not the host's address
            order.pop("address")
    return {
        "restaurant_name": catalogue.restaurants[group.restaurant_id].name,
        "status": group.status,
        "expired": group.status == "OPEN" and group.expires_at <= datetime.now(UTC),
        "joined": member is not None,
        "is_host": user_id == group.host_id,
        "members": people,
        "total": sum(line["line_total"] for p in people for line in p["items"]),
        "order": order,
    }
