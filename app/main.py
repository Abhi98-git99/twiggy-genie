"""One FastAPI app serves the REST API and the MCP endpoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.config import settings
from app.db.engine import engine
from app.mcp_server.server import build_mcp_app, mcp

mcp_app = build_mcp_app()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():  # required: a mounted app's lifespan does not run
        yield
    await engine.dispose()


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)


@app.get("/api/health")
async def health():
    async with engine.connect() as conn:
        await conn.execute(text("select 1"))
    return {"ok": True, "app": "twiggy-genie", "commit": settings.render_git_commit[:7]}


# Mounted last: it serves /mcp.
app.mount("/", mcp_app)
