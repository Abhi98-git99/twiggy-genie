"""One FastAPI app serves the REST API and the MCP endpoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import account, chat, commerce, groups
from app.config import settings
from app.db.engine import engine
from app.db.seed import load_catalogue
from app.domain.groups import GroupError
from app.mcp_server.server import build_mcp_app, mcp
from app.runtime import set_catalogue
from app.web import add_web

mcp_app = build_mcp_app()


@asynccontextmanager
async def lifespan(app: FastAPI):
    set_catalogue(await load_catalogue())
    async with mcp.session_manager.run():  # required: a mounted app's lifespan does not run
        yield
    await engine.dispose()


# The Swagger page loads scripts from a CDN, which our Content-Security-Policy blocks.
app = FastAPI(title="Twiggy Genie", lifespan=lifespan, docs_url=None, redoc_url=None)
app.include_router(account.router)
app.include_router(commerce.router)
app.include_router(chat.router)
app.include_router(groups.router)


@app.exception_handler(LookupError)
async def missing_profile(request: Request, error: LookupError):
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.exception_handler(GroupError)
async def group_refusal(request: Request, error: GroupError):
    return JSONResponse(
        {"detail": error.message, "error_code": error.code}, status_code=error.status
    )


@app.get("/api/health")
async def health():
    async with engine.connect() as conn:
        await conn.execute(text("select 1"))
    return {"ok": True, "app": "twiggy-genie", "commit": settings.render_git_commit[:7]}


add_web(app)
# Mounted last: it serves /mcp.
app.mount("/", mcp_app)
