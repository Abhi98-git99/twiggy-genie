"""Tracking and cancelling. Status is computed from time and saved when it advances."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Order, OrderEvent, OrderItem
from app.domain import schemas, status
from app.domain.catalogue import Catalogue
from app.domain.services import fail
from app.domain.types import ErrorCode


async def advance(db: AsyncSession, order: Order) -> None:
    """Bring a locked order up to date, writing one history row per step passed."""
    if order.status in status.FINAL:
        return
    current = status.status_at(order.placed_at, datetime.now(UTC), settings.sim_speed)
    for step in status.steps_between(order.status, current):
        after = dict(status.TIMELINE)[step] / settings.sim_speed
        row = insert(OrderEvent).values(
            order_id=order.id, status=step, at=order.placed_at + timedelta(seconds=after)
        )
        await db.execute(row.on_conflict_do_nothing())
        order.status = step


async def order_out(db: AsyncSession, catalogue: Catalogue, order: Order) -> schemas.OrderOut:
    items = await db.scalars(
        select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.dish_id)
    )
    events = await db.scalars(
        select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.at)
    )
    return schemas.OrderOut(
        order_id=order.id,
        status=order.status,
        restaurant_id=order.restaurant_id,
        restaurant_name=catalogue.restaurants[order.restaurant_id].name,
        items=[
            schemas.CartLine(
                dish_id=i.dish_id,
                name=i.name,
                unit_price=i.unit_price,
                quantity=i.quantity,
                line_total=i.unit_price * i.quantity,
            )
            for i in items
        ],
        total=order.total,
        address=order.address,
        eta_minutes=order.eta_minutes,
        placed_at=order.placed_at,
        history=[{"status": e.status, "at": e.at.isoformat()} for e in events],
    )


async def _find(db: AsyncSession, user_id: int, order_id: int | None) -> Order | None:
    """This user's order by id, or their latest. Row-locked."""
    stmt = select(Order).where(Order.user_id == user_id)
    stmt = stmt.where(Order.id == order_id) if order_id else stmt.order_by(Order.id.desc()).limit(1)
    return await db.scalar(stmt.with_for_update())


async def track_order(
    db: AsyncSession, catalogue: Catalogue, user_id: int, order_id: int | None = None
) -> schemas.OrderResult:
    order = await _find(db, user_id, order_id)
    if order is None:
        return fail(schemas.OrderResult, ErrorCode.NOT_FOUND, "No such order.")
    await advance(db, order)
    result = await order_out(db, catalogue, order)
    await db.commit()
    return schemas.OrderResult(message=f"Order #{order.id} is {order.status}.", order=result)


async def cancel_order(
    db: AsyncSession, catalogue: Catalogue, user_id: int, order_id: int
) -> schemas.OrderResult:
    order = await _find(db, user_id, order_id)
    if order is None:
        return fail(schemas.OrderResult, ErrorCode.NOT_FOUND, "No such order.")
    await advance(db, order)
    if order.status not in status.CANCELLABLE:
        result = await order_out(db, catalogue, order)
        await db.commit()
        return fail(
            schemas.OrderResult,
            ErrorCode.CANNOT_CANCEL,
            f"Order #{order.id} is {order.status}; only PLACED or ACCEPTED can be cancelled.",
            order=result,
        )
    order.status = status.CANCELLED
    db.add(OrderEvent(order_id=order.id, status=status.CANCELLED, at=datetime.now(UTC)))
    await db.flush()
    result = await order_out(db, catalogue, order)
    await db.commit()
    return schemas.OrderResult(message=f"Order #{order.id} cancelled.", order=result)


async def recent_orders(db: AsyncSession, catalogue: Catalogue, user_id: int, limit: int = 10):
    stmt = select(Order).where(Order.user_id == user_id).order_by(Order.id.desc()).limit(limit)
    orders = (await db.scalars(stmt.with_for_update())).all()
    for order in orders:
        await advance(db, order)
    result = [await order_out(db, catalogue, order) for order in orders]
    await db.commit()
    return result
