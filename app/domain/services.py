"""Catalogue and cart operations. REST and MCP both call these.

Every function that touches user data takes `user_id` and filters by it.
"""

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Cart, CartItem, Conversation, Profile
from app.domain import guards, schemas, search
from app.domain.catalogue import Catalogue
from app.domain.eta import eta_minutes
from app.domain.types import Allergen, Diet, ErrorCode, normalize_allergens

MAX_QUANTITY = 50


def fail(model: type[schemas.Result], code: ErrorCode, message: str, **data):
    return model(ok=False, error_code=code, message=message, **data)


async def get_profile(db: AsyncSession, user_id: int) -> Profile:
    profile = await db.get(Profile, user_id)
    if profile is None:
        raise LookupError("This account has no profile yet. Save your profile first.")
    return profile


async def lock_cart(db: AsyncSession, user_id: int) -> Cart:
    """The user's one cart, created if needed and row-locked until the transaction ends."""
    await db.execute(insert(Cart).values(user_id=user_id).on_conflict_do_nothing())
    stmt = select(Cart).where(Cart.user_id == user_id).with_for_update()
    return (await db.execute(stmt.execution_options(populate_existing=True))).scalar_one()


async def cart_items(db: AsyncSession, cart: Cart, catalogue: Catalogue):
    stmt = select(CartItem).where(CartItem.cart_id == cart.id).order_by(CartItem.dish_id)
    rows = await db.scalars(stmt.execution_options(populate_existing=True))
    return [(catalogue.dishes[row.dish_id], row.quantity) for row in rows]


def rules_for(profile: Profile, cart: Cart | None = None, **extra) -> guards.Rules:
    """Profile rules, tightened by what was said in chat (G8). Nothing can loosen them."""
    return guards.Rules(
        diet=guards.strictest_diet(profile.diet, cart and cart.extra_diet, extra.get("diet")),
        allergens=frozenset(profile.allergens)
        | frozenset(cart.extra_allergens if cart else [])
        | frozenset(extra.get("allergens") or []),
        city=profile.city,
        max_total=cart.max_total if cart else None,
    )


def cart_view(cart: Cart | None, items, profile: Profile, catalogue: Catalogue) -> schemas.CartView:
    rules = rules_for(profile, cart)
    restaurant = catalogue.restaurants.get(cart.restaurant_id) if cart and items else None
    total = guards.cart_total(items)
    warnings = []
    if restaurant:
        warnings = [v.message for v in guards.check_cart(items, restaurant, rules)]
        warnings += guards.budget_warnings(total, profile.default_budget)
    return schemas.CartView(
        restaurant_id=restaurant.id if restaurant else None,
        restaurant_name=restaurant.name if restaurant else None,
        items=[
            schemas.CartLine(
                dish_id=d.id,
                name=d.name,
                unit_price=d.price,
                quantity=q,
                line_total=d.price * q,
            )
            for d, q in items
        ],
        total=total,
        eta_minutes=eta_minutes([d for d, _ in items], restaurant, profile.lat, profile.lng)
        if restaurant
        else None,
        constraints=schemas.Constraints(
            diet=rules.diet,
            allergens=sorted(rules.allergens),
            city=rules.city,
            max_total=rules.max_total,
        ),
        warnings=warnings,
        version=cart.version if cart else 0,
    )


async def view_cart(db: AsyncSession, catalogue: Catalogue, user_id: int) -> schemas.CartResult:
    profile = await get_profile(db, user_id)
    cart = await db.scalar(select(Cart).where(Cart.user_id == user_id))
    items = await cart_items(db, cart, catalogue) if cart else []
    return schemas.CartResult(cart=cart_view(cart, items, profile, catalogue))


async def add_to_cart(
    db: AsyncSession,
    catalogue: Catalogue,
    user_id: int,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
    max_total: int | None = None,
    exclude_allergens: list[str] | None = None,
    diet: str | None = None,
) -> schemas.CartResult:
    allergens, unknown = normalize_allergens(exclude_allergens or [])
    if unknown:
        allowed = ", ".join(Allergen)
        return fail(
            schemas.CartResult,
            ErrorCode.INVALID_INPUT,
            f"Unknown allergen {unknown}. Allowed: {allowed}.",
        )
    if diet and diet not in list(Diet):
        return fail(
            schemas.CartResult, ErrorCode.INVALID_INPUT, f"Unknown diet. Allowed: {list(Diet)}."
        )
    profile = await get_profile(db, user_id)
    cart = await lock_cart(db, user_id)
    items = await cart_items(db, cart, catalogue)

    # Restrictions are saved even when the add below is refused, so a retry cannot drop them.
    before = (cart.max_total, set(cart.extra_allergens), cart.extra_diet)
    cart.max_total = guards.tightest_total(cart.max_total, max_total)
    cart.extra_allergens = sorted(set(cart.extra_allergens) | allergens)
    if diet:
        cart.extra_diet = guards.strictest_diet(diet, cart.extra_diet)
    if (cart.max_total, set(cart.extra_allergens), cart.extra_diet) != before:
        cart.version += 1

    async def refuse(code: ErrorCode, message: str):
        await db.commit()
        return fail(
            schemas.CartResult, code, message, cart=cart_view(cart, items, profile, catalogue)
        )

    dish = catalogue.dishes.get(dish_id)
    if dish is None:
        return await refuse(ErrorCode.NOT_FOUND, f"No dish with id {dish_id}.")
    restaurant = catalogue.restaurants[dish.restaurant_id]
    violations = guards.check_dish(dish, restaurant, rules_for(profile, cart))
    if violations:
        return await refuse(violations[0].code, " ".join(v.message for v in violations))

    other_restaurant = bool(items) and cart.restaurant_id != restaurant.id
    if other_restaurant and not replace_cart:
        current = catalogue.restaurants[cart.restaurant_id].name
        return await refuse(
            ErrorCode.CART_RESTAURANT_CONFLICT,
            f"The cart has items from {current}. Set replace_cart to start over.",
        )
    kept = [] if other_restaurant else items
    new_quantity = quantity + next((q for d, q in kept if d.id == dish.id), 0)
    if not 1 <= quantity or new_quantity > MAX_QUANTITY:
        return await refuse(ErrorCode.INVALID_INPUT, f"Quantity must be 1 to {MAX_QUANTITY}.")
    new_items = [(d, q) for d, q in kept if d.id != dish.id] + [(dish, new_quantity)]
    over = guards.check_total(guards.cart_total(new_items), cart.max_total)
    if over:
        return await refuse(over.code, over.message)

    if other_restaurant:
        await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    stmt = insert(CartItem).values(cart_id=cart.id, dish_id=dish.id, quantity=new_quantity)
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["cart_id", "dish_id"], set_={"quantity": new_quantity}
        )
    )
    cart.restaurant_id = restaurant.id
    cart.version += 1
    items = sorted(new_items, key=lambda pair: pair[0].id)
    await db.commit()
    message = f"Added {quantity} x {dish.name}."
    return schemas.CartResult(message=message, cart=cart_view(cart, items, profile, catalogue))


async def update_cart_item(
    db: AsyncSession, catalogue: Catalogue, user_id: int, dish_id: str, quantity: int
) -> schemas.CartResult:
    """Set the quantity of a dish already in the cart. 0 removes it."""
    profile = await get_profile(db, user_id)
    cart = await lock_cart(db, user_id)
    items = await cart_items(db, cart, catalogue)

    def refuse(code: ErrorCode, message: str):
        view = cart_view(cart, items, profile, catalogue)
        return fail(schemas.CartResult, code, message, cart=view)

    dish = next((d for d, _ in items if d.id == dish_id), None)
    if dish is None:
        return refuse(ErrorCode.NOT_FOUND, f"{dish_id} is not in the cart.")
    if not 0 <= quantity <= MAX_QUANTITY:
        return refuse(ErrorCode.INVALID_INPUT, f"Quantity must be 0 to {MAX_QUANTITY}.")
    new_items = [(d, quantity if d.id == dish_id else q) for d, q in items]
    new_items = [(d, q) for d, q in new_items if q > 0]
    # Removing is always allowed; increasing must still pass every guard.
    if quantity > dict((d.id, q) for d, q in items)[dish_id]:
        restaurant = catalogue.restaurants[dish.restaurant_id]
        violations = guards.check_dish(dish, restaurant, rules_for(profile, cart))
        over = guards.check_total(guards.cart_total(new_items), cart.max_total)
        if over:
            violations.append(over)
        if violations:
            return refuse(violations[0].code, " ".join(v.message for v in violations))

    where = (CartItem.cart_id == cart.id, CartItem.dish_id == dish_id)
    if quantity == 0:
        await db.execute(delete(CartItem).where(*where))
    else:
        (await db.execute(select(CartItem).where(*where))).scalar_one().quantity = quantity
    cart.version += 1
    await db.commit()
    return schemas.CartResult(
        message="Cart updated.", cart=cart_view(cart, new_items, profile, catalogue)
    )


async def clear_cart(db: AsyncSession, catalogue: Catalogue, user_id: int) -> schemas.CartResult:
    """Empty the cart and forget chat restrictions. Only the signed-in web user can call this."""
    profile = await get_profile(db, user_id)
    cart = await lock_cart(db, user_id)
    await reset_cart(db, cart)
    for chat in await db.scalars(select(Conversation).where(Conversation.user_id == user_id)):
        chat.state = {k: v for k, v in (chat.state or {}).items() if k not in ("said", "pending")}
    await db.commit()
    return schemas.CartResult(message="Cart cleared.", cart=cart_view(cart, [], profile, catalogue))


async def reset_cart(db: AsyncSession, cart: Cart) -> None:
    await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id, cart.max_total, cart.extra_diet = None, None, None
    cart.extra_allergens = []
    cart.version += 1


def _constraints(rules: guards.Rules, f: search.Filters) -> list[str]:
    applied = [f"city={rules.city}", f"diet={rules.diet}"]
    if rules.allergens:
        applied.append(f"no {', '.join(sorted(rules.allergens))}")
    applied += [f"{name}={value}" for name, value in vars(f).items() if value not in (None, False)]
    return applied


async def search_restaurants(
    db: AsyncSession,
    catalogue: Catalogue,
    user_id: int,
    filters: search.Filters,
    exclude_allergens: list[str] | None = None,
    limit: int = 5,
) -> schemas.SearchResult:
    allergens, unknown = normalize_allergens(exclude_allergens or [])
    if unknown:
        return fail(
            schemas.SearchResult,
            ErrorCode.INVALID_INPUT,
            f"Unknown allergen {unknown}. Allowed: {', '.join(Allergen)}.",
        )
    profile = await get_profile(db, user_id)
    cart = await db.scalar(select(Cart).where(Cart.user_id == user_id))
    rules = rules_for(profile, cart, allergens=allergens)
    found = search.search(catalogue, rules, profile.lat, profile.lng, filters)
    applied = _constraints(rules, filters)
    if not found.matches:
        message = f"No match in {rules.city}: nothing left after filtering by {found.removed_by}."
        closed = filters.query and search.closed_by_name(catalogue, rules.city, filters.query)
        if closed:
            message = f"{closed.name} is closed right now and cannot take orders."
        elif filters.query:
            similar = search.similar_names(catalogue, rules.city, filters.query)
            if similar:
                message += f" Restaurants with a similar name: {', '.join(similar)}."
        return schemas.SearchResult(message=message, applied_constraints=applied)
    groups = search.group_by_restaurant(found.matches, max(1, min(limit, 10)))
    restaurants = [
        schemas.SearchRestaurant(
            **schemas.restaurant_fields(ms[0].restaurant, max(m.eta for m in ms)),
            dishes=[schemas.DishOut(**schemas.dish_fields(m.dish)) for m in ms],
        )
        for ms in groups
    ]
    return schemas.SearchResult(
        message=f"{len(restaurants)} restaurants.",
        applied_constraints=applied,
        restaurants=restaurants,
    )


async def get_menu(
    db: AsyncSession, catalogue: Catalogue, user_id: int, restaurant_id: str
) -> schemas.MenuResult:
    profile = await get_profile(db, user_id)
    restaurant = catalogue.restaurants.get(restaurant_id)
    if restaurant is None:
        return fail(
            schemas.MenuResult, ErrorCode.NOT_FOUND, f"No restaurant with id {restaurant_id}."
        )
    cart = await db.scalar(select(Cart).where(Cart.user_id == user_id))
    rules = rules_for(profile, cart)
    dishes = []
    for dish in catalogue.menus[restaurant_id]:
        reasons = [v.message for v in guards.check_dish(dish, restaurant, rules)]
        dishes.append(
            schemas.MenuDish(
                **schemas.dish_fields(dish), allowed=not reasons, blocked_reasons=reasons
            )
        )
    eta = eta_minutes(list(catalogue.menus[restaurant_id]), restaurant, profile.lat, profile.lng)
    return schemas.MenuResult(
        restaurant=schemas.RestaurantOut(**schemas.restaurant_fields(restaurant, eta)),
        dishes=dishes,
    )
