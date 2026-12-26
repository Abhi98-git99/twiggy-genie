"""Idempotent seed of the catalogue, keeping the dataset's ids. Safe to run on every start."""

import asyncio
import sys

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.engine import Session, engine
from app.db.models import DishRow, RestaurantRow
from app.domain.catalogue import Catalogue, build, load_json
from app.domain.types import Dish, Restaurant


async def upsert(db: AsyncSession, model, rows: list[dict]) -> None:
    stmt = insert(model)
    updated = {c.name: stmt.excluded[c.name] for c in model.__table__.columns if c.name != "id"}
    await db.execute(stmt.on_conflict_do_update(index_elements=["id"], set_=updated), rows)


async def seed() -> None:
    restaurants, dishes = load_json()
    async with Session() as db, db.begin():
        await upsert(db, RestaurantRow, restaurants)
        await upsert(db, DishRow, dishes)
        counts = [
            await db.scalar(select(func.count()).select_from(m)) for m in (RestaurantRow, DishRow)
        ]
    print(f"seeded: {counts[0]} restaurants, {counts[1]} dishes")


def _fields(row, names) -> dict:
    return {name: getattr(row, name) for name in names}


async def load_catalogue() -> Catalogue:
    """Read the catalogue from the database into memory."""
    async with Session() as db:
        restaurants = (await db.scalars(select(RestaurantRow))).all()
        dishes = (await db.scalars(select(DishRow))).all()
    return build(
        [Restaurant(**_fields(r, Restaurant.__dataclass_fields__)) for r in restaurants],
        [
            Dish(**{**_fields(d, Dish.__dataclass_fields__), "allergens": frozenset(d.allergens)})
            for d in dishes
        ],
    )


async def main() -> None:
    await seed()
    await engine.dispose()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(main())
