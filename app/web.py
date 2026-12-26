"""Serve the built React app, and add security headers to every response."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import MutableHeaders

from app.config import settings

DIST = Path(__file__).resolve().parents[1] / "web" / "dist"
# Explicit routes, not a catch-all, so nothing here can swallow /mcp.
PAGES = ("/", "/login", "/signup", "/profile", "/connect", "/group", "/group/{code}")

HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "connect-src 'self' https://api.open-meteo.com; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
}


class SecurityHeaders:
    """Plain ASGI middleware, so streamed responses pass through untouched."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def add(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in HEADERS.items():
                    headers[name] = value
                if settings.secure_cookies:
                    headers["Strict-Transport-Security"] = "max-age=31536000"
            await send(message)

        await self.app(scope, receive, add if scope["type"] == "http" else send)


def add_web(app: FastAPI) -> None:
    app.add_middleware(SecurityHeaders)
    if not DIST.exists():  # API-only, for example in tests
        return
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    async def index():
        return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})

    async def favicon():
        return FileResponse(DIST / "favicon.svg")

    for path in PAGES:
        app.add_api_route(path, index, include_in_schema=False)
    app.add_api_route("/favicon.svg", favicon, include_in_schema=False)
