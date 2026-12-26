"""`python -m app` migrates the database, seeds the catalogue and starts the server."""

import asyncio
import sys

import uvicorn
from alembic import command
from alembic.config import Config

from app.config import settings
from app.db.seed import seed


def run(coroutine):
    # psycopg's async mode does not work on Windows' default event loop.
    if sys.platform == "win32":
        return asyncio.run(coroutine, loop_factory=asyncio.SelectorEventLoop)
    return asyncio.run(coroutine)


def step(text: str) -> None:
    """Startup progress, so a stuck deploy shows where it stopped."""
    print(f"startup: {text}", flush=True)


async def prepare_and_serve() -> None:
    step("seeding the catalogue")
    await seed()
    step(f"starting the server on port {settings.port}")
    server = uvicorn.Server(
        uvicorn.Config("app.main:app", host="0.0.0.0", port=settings.port, access_log=True)
    )
    await server.serve()


def main() -> None:
    step("migrating the database")
    command.upgrade(Config("alembic.ini"), "head")
    run(prepare_and_serve())


if __name__ == "__main__":
    main()
