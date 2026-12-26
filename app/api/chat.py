"""The chat endpoint: one POST per message, answered as a stream of server-sent events."""

import asyncio
import json

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agent.chat import run_turn
from app.api import ratelimit
from app.api.deps import DB, AnyUser
from app.config import settings
from app.db.models import Conversation, Message, Profile

router = APIRouter(prefix="/api")
_running: set[asyncio.Task] = set()
_busy: dict[int, asyncio.Lock] = {}  # one turn at a time per user


class ChatIn(BaseModel):
    message: str = Field("", max_length=500)
    conversation_id: int | None = None
    confirm: bool = False


@router.post("/chat")
async def chat(body: ChatIn, user_id: AnyUser, db: DB):
    ratelimit.check(f"chat:{user_id}", settings.chat_messages_per_minute)
    if await db.get(Profile, user_id) is None:
        raise LookupError("Save your profile first.")
    queue: asyncio.Queue = asyncio.Queue()

    def emit(event: str, data: dict) -> None:
        queue.put_nowait(f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n")

    async def work():
        try:
            async with _busy.setdefault(user_id, asyncio.Lock()):
                await run_turn(user_id, body.conversation_id, body.message, body.confirm, emit)
        finally:
            queue.put_nowait(None)

    # Its own task: the turn finishes and is saved even if the browser disconnects.
    task = asyncio.create_task(work())
    _running.add(task)
    task.add_done_callback(_running.discard)

    async def stream():
        while (event := await queue.get()) is not None:
            yield event

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/conversations/latest")
async def latest_conversation(user_id: AnyUser, db: DB):
    """So a page reload keeps the chat and any order waiting for a yes."""
    conversation = await db.scalar(
        select(Conversation)
        .where(Conversation.user_id == user_id)
        .order_by(Conversation.id.desc())
        .limit(1)
    )
    if conversation is None:
        return {"conversation_id": None, "messages": [], "preview": None}
    rows = await db.scalars(
        select(Message).where(Message.conversation_id == conversation.id).order_by(Message.id)
    )
    pending = (conversation.state or {}).get("pending")
    return {
        "conversation_id": conversation.id,
        "messages": [{"role": m.role, "content": m.content} for m in rows],
        "preview": pending["preview"] if pending else None,
    }
