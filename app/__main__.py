"""`python -m app` starts the server."""

import asyncio
import sys

import uvicorn

from app.config import settings


def main() -> None:
    server = uvicorn.Server(
        uvicorn.Config("app.main:app", host="0.0.0.0", port=settings.port, access_log=True)
    )
    # psycopg's async mode does not work on Windows' default event loop.
    if sys.platform == "win32":
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(server.serve())


if __name__ == "__main__":
    main()
