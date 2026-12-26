"""Preview and place. The confirmation id is the only road to an order (rule G7)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Cart, Confirmation, Order, OrderEvent, OrderItem, Profile
from app.domain import guards, schemas
from app.domain.catalogue import Catalogue
from app.domain.orders import order_out
from app.domain.security import new_token, token_hash
from app.domain.services import (
    cart_items,
    cart_view,
    fail,
    get_profile,
    lock_cart,
    reset_cart,
    rules_for,
)
from app.domain.types import ErrorCode

CONFIRMATION_TTL = timedelta(minutes=5)


def address_hash(profile: Profile) -> str:
    return token_hash(f"{profile.city}|{profile.address_line}|{profile.lat}|{profile.lng}")


def issue(db: AsyncSession, cart: Cart, profile: Profile, total: int, stage: int):
    """A new confirmation, bound to this exact cart and address."""
    token = new_token()
    expires_at = datetime.now(UTC) + CONFIRMATION_TTL
    db.add(
        Confirmation(
            token_hash=token_hash(token),
            user_id=cart.user_id,
            cart_id=cart.id,
            cart_version=cart.version,
            total=total,
            address_hash=address_hash(profile),
            stage=stage,
            expires_at=expires_at,
        )
    )
    return token, expires_at


async def preview_order(
    db: AsyncSession, catalogue: Catalogue, user_id: int
) -> schemas.PreviewResult:
    profile = await get_profile(db, user_id)
    cart = await lock_cart(db, user_id)
    items = await cart_items(db, cart, catalogue)
    if not items:
        return fail(schemas.PreviewResult, ErrorCode.CART_EMPTY, "The cart is empty.")
    view = cart_view(cart, items, profile, catalogue)
    restaurant = catalogue.restaurants[cart.restaurant_id]
    violations = guards.check_cart(items, restaurant, rules_for(profile, cart))
    if violations:
        message = " ".join(v.message for v in violations)
        return fail(schemas.PreviewResult, violations[0].code, message, cart=view)
    token, expires_at = issue(db, cart, profile, view.total, stage=1)
    await db.commit()
    second = guards.needs_second_confirmation(view.total)
    message = "Show this to the user and wait for a clear yes before place_order."
    if second:
        message += f" Above ₹{guards.HIGH_VALUE_LIMIT}: the user must confirm twice."
    return schemas.PreviewResult(
        message=message,
        confirmation_id=token,
        expires_at=expires_at,
        requires_second_confirmation=second,
        address=profile.address_line,
        cart=view,
    )


async def _consume(db: AsyncSession, user_id: int, confirmation_id: str):
    """Single use, in one statement: of two parallel calls only one gets a row back."""
    digest = token_hash(confirmation_id)
    stmt = (
        update(Confirmation)
        .where(
            Confirmation.token_hash == digest,
            Confirmation.user_id == user_id,
            Confirmation.used_at.is_(None),
            Confirmation.expires_at > func.now(),
        )
        .values(used_at=func.now())
        .returning(Confirmation)
    )
    consumed = (await db.execute(stmt)).scalar_one_or_none()
    if consumed:
        return consumed, None
    # Explain the failure. Another user's id looks exactly like a made-up one.
    row = await db.scalar(
        select(Confirmation).where(
            Confirmation.token_hash == digest, Confirmation.user_id == user_id
        )
    )
    if row is None:
        code, text = ErrorCode.CONFIRMATION_INVALID, "Unknown confirmation id."
    elif row.used_at:
        code, text = ErrorCode.CONFIRMATION_USED, "This confirmation was already used."
    else:
        code, text = ErrorCode.CONFIRMATION_EXPIRED, "This confirmation has expired."
    return None, fail(schemas.OrderResult, code, f"{text} Call preview_order again.")


async def place_order(
    db: AsyncSession, catalogue: Catalogue, user_id: int, confirmation_id: str
) -> schemas.OrderResult:
    confirmation, error = await _consume(db, user_id, confirmation_id)
    if error:
        return error
    profile = await get_profile(db, user_id)
    cart = await lock_cart(db, user_id)
    items = await cart_items(db, cart, catalogue)

    async def refuse(code: ErrorCode, message: str, **data):
        await db.commit()  # the confirmation stays spent
        return fail(schemas.OrderResult, code, message, **data)

    if (
        not items
        or cart.id != confirmation.cart_id
        or cart.version != confirmation.cart_version
        or guards.cart_total(items) != confirmation.total
        or address_hash(profile) != confirmation.address_hash
    ):
        return await refuse(
            ErrorCode.CART_CHANGED, "The cart or address changed. Call preview_order again."
        )
    restaurant = catalogue.restaurants[cart.restaurant_id]
    violations = guards.check_cart(items, restaurant, rules_for(profile, cart))
    if violations:
        return await refuse(violations[0].code, " ".join(v.message for v in violations))
    total = confirmation.total
    if guards.needs_second_confirmation(total) and confirmation.stage < 2:
        token, _ = issue(db, cart, profile, total, stage=2)
        return await refuse(
            ErrorCode.SECOND_CONFIRMATION_REQUIRED,
            f"Total ₹{total} is above ₹{guards.HIGH_VALUE_LIMIT}. Tell the user the total and ask "
            "again. Only after a second yes, call place_order with this new confirmation_id.",
            confirmation_id=token,
            total=total,
        )

    view = cart_view(cart, items, profile, catalogue)
    now = datetime.now(UTC)
    order = Order(
        user_id=user_id,
        restaurant_id=restaurant.id,
        status="PLACED",
        total=total,
        address=profile.address_line,
        eta_minutes=view.eta_minutes,
        placed_at=now,
    )
    db.add(order)
    await db.flush()
    db.add_all(
        OrderItem(
            order_id=order.id,
            dish_id=line.dish_id,
            name=line.name,
            unit_price=line.unit_price,
            quantity=line.quantity,
        )
        for line in view.items
    )
    db.add(OrderEvent(order_id=order.id, status="PLACED", at=now))
    await reset_cart(db, cart)
    await db.flush()
    result = await order_out(db, catalogue, order)
    await db.commit()
    return schemas.OrderResult(message=f"Order #{order.id} placed.", order=result, total=total)
