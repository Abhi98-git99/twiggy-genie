"""Load the conversation, run one turn, save what happened."""

import logging

from sqlalchemy import select

from app.agent import mcp_client
from app.agent.confirm import is_clear_yes
from app.agent.llm import LLM
from app.agent.loop import Turn
from app.agent.suggesting import is_suggestion_request, offer_suggestions
from app.db.engine import Session
from app.db.models import Conversation, Message, Order, OrderItem, Profile

log = logging.getLogger("genie.chat")
HISTORY = 12


async def load_conversation(db, user_id: int, conversation_id: int | None) -> Conversation:
    """This user's conversation, or a new one. Another user's id starts a new one."""
    if conversation_id:
        found = await db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id, Conversation.user_id == user_id
            )
        )
        if found:
            return found
    conversation = Conversation(user_id=user_id, state={})
    db.add(conversation)
    await db.commit()
    return conversation


async def _context(db, user_id: int, conversation_id: int):
    profile = await db.get(Profile, user_id)
    if profile is None:
        raise LookupError("Save your profile first.")
    me = {
        "diet": profile.diet,
        "allergens": profile.allergens,
        "city": profile.city,
        "default_budget": profile.default_budget,
    }
    rows = (
        await db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id.desc())
            .limit(HISTORY)
        )
    ).all()
    history = [{"role": m.role, "content": m.content} for m in reversed(rows)]
    # "Your usual": past dishes. Ordering one again still goes through every guard.
    past = await db.execute(
        select(Order.restaurant_id, OrderItem.dish_id, OrderItem.name)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(Order.user_id == user_id, Order.status != "CANCELLED")
        .order_by(Order.id.desc())
        .limit(6)
    )
    orders = [{"restaurant_id": r, "dish_id": d, "name": n} for r, d, n in past]
    return me, history, orders


async def run_turn(
    user_id: int,
    conversation_id: int | None,
    message: str,
    confirm: bool,
    emit,
    llm: LLM | None = None,
) -> None:
    """`confirm` is the Confirm button; typing a clear yes does the same."""
    async with Session() as db:
        conversation = await load_conversation(db, user_id, conversation_id)
        state = dict(conversation.state or {})
        me, history, orders = await _context(db, user_id, conversation.id)
    message = "yes" if confirm else message.strip()
    turn = None
    try:
        async with mcp_client.connect(user_id) as session:
            turn = Turn(session, llm or LLM(), state, emit)
            if state.get("pending") and (confirm or is_clear_yes(message)):
                await turn.confirm()
            elif confirm:
                turn.say("There is nothing waiting to be confirmed.")
            elif is_suggestion_request(message):
                state.pop("pending", None)
                await offer_suggestions(turn, user_id)
            else:
                await turn.respond(message, history, me, orders)
    except Exception:
        log.exception("chat turn failed")
        state.pop("pending", None)
        emit(
            "error",
            {"message": "Genie could not reach its language model. Your cart is safe. Try again."},
        )
    async with Session() as db:
        stored = await db.get(Conversation, conversation.id)
        stored.state = state
        db.add(Message(conversation_id=stored.id, role="user", content=message))
        if turn and turn.text:
            db.add(Message(conversation_id=stored.id, role="assistant", content="".join(turn.text)))
        await db.commit()
    emit(
        "done",
        {
            "conversation_id": conversation.id,
            "reply": "".join(turn.text) if turn else "",
            "asked": bool(turn and turn.asked),
            "pending": bool(state.get("pending")),
            "tool_calls": turn.tool_calls if turn else 0,
            "usage": turn.usage if turn else {},
        },
    )
