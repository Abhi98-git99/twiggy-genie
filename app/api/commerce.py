"""REST routes for search, menu, cart and orders. Same service layer as the MCP tools."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import DB, AnyUser, WebUser
from app.db.engine import Session
from app.domain import browse, checkout, orders, schemas, search, services, status
from app.runtime import catalogue

router = APIRouter(prefix="/api")


@router.get("/search", response_model=schemas.SearchResult)
async def search_restaurants(
    user_id: AnyUser,
    db: DB,
    query: str | None = Query(None, max_length=100),
    cuisine: str | None = Query(None, max_length=50),
    veg_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: Annotated[list[str] | None, Query()] = None,
    limit: int = 5,
):
    filters = search.Filters(
        query,
        cuisine,
        veg_only,
        max_price,
        min_rating,
        max_eta_minutes,
        min_spice,
        max_spice,
    )
    return await browse.search_restaurants(
        db, catalogue(), user_id, filters, exclude_allergens, limit
    )


@router.get("/restaurants/{restaurant_id}/menu", response_model=schemas.MenuResult)
async def menu(restaurant_id: str, user_id: AnyUser, db: DB):
    return await browse.get_menu(db, catalogue(), user_id, restaurant_id)


class CartAdd(BaseModel):
    dish_id: str = Field(max_length=10)
    quantity: int = Field(1, ge=1, le=50)
    replace_cart: bool = False
    max_total: int | None = Field(None, ge=1)
    exclude_allergens: list[str] | None = None
    diet: str | None = None


class CartQuantity(BaseModel):
    quantity: int = Field(ge=0, le=50)


@router.get("/cart", response_model=schemas.CartResult)
async def view_cart(user_id: AnyUser, db: DB):
    return await services.view_cart(db, catalogue(), user_id)


@router.post("/cart/items", response_model=schemas.CartResult)
async def add_item(body: CartAdd, user_id: AnyUser, db: DB):
    return await services.add_to_cart(db, catalogue(), user_id, **body.model_dump())


@router.patch("/cart/items/{dish_id}", response_model=schemas.CartResult)
async def update_item(dish_id: str, body: CartQuantity, user_id: AnyUser, db: DB):
    return await services.update_cart_item(db, catalogue(), user_id, dish_id, body.quantity)


@router.delete("/cart", response_model=schemas.CartResult)
async def clear_cart(user_id: WebUser, db: DB):
    """Browser only: it also lifts chat restrictions, which no agent may do."""
    return await services.clear_cart(db, catalogue(), user_id)


class Place(BaseModel):
    confirmation_id: str = Field(max_length=100)


@router.post("/checkout/preview", response_model=schemas.PreviewResult)
async def preview(user_id: AnyUser, db: DB):
    return await checkout.preview_order(db, catalogue(), user_id)


@router.post("/checkout/place", response_model=schemas.OrderResult)
async def place(body: Place, user_id: AnyUser, db: DB):
    return await checkout.place_order(db, catalogue(), user_id, body.confirmation_id)


@router.get("/orders", response_model=list[schemas.OrderOut])
async def list_orders(user_id: AnyUser, db: DB):
    return await orders.recent_orders(db, catalogue(), user_id)


@router.get("/orders/{order_id}", response_model=schemas.OrderResult)
async def get_order(order_id: int, user_id: AnyUser, db: DB):
    result = await orders.track_order(db, catalogue(), user_id, order_id)
    if not result.ok:
        raise HTTPException(404, result.message)
    return result


@router.post("/orders/{order_id}/cancel", response_model=schemas.OrderResult)
async def cancel(order_id: int, user_id: AnyUser, db: DB):
    return await orders.cancel_order(db, catalogue(), user_id, order_id)


@router.get("/orders/{order_id}/events")
async def order_events(order_id: int, user_id: AnyUser, db: DB):
    """Live tracking: an SSE stream that sends the order each time its status changes."""
    first = await orders.track_order(db, catalogue(), user_id, order_id)
    if not first.ok:
        raise HTTPException(404, first.message)

    async def stream():
        result, sent = first, None
        for _ in range(900):  # about 30 minutes; the browser reconnects if needed
            if result.order.status != sent:
                sent = result.order.status
                yield f"event: order_status\ndata: {result.order.model_dump_json()}\n\n"
            if sent in status.FINAL:
                return
            await asyncio.sleep(2)
            async with Session() as fresh:
                result = await orders.track_order(fresh, catalogue(), user_id, order_id)
            yield ": keep-alive\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
