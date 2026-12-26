"""The hand-written tool loop. The model proposes; code decides what actually happens."""

import json
import re

from app.agent import constraints, mcp_client, trace
from app.agent.prompt import ASK_USER, SYSTEM, compact_search, state_block

MAX_STEPS = 8
CART_CHANGING = {"add_to_cart", "update_cart_item"}
CANCEL_WORDS = re.compile(r"cancel|call off|radd|band kar", re.IGNORECASE)
HINGLISH = re.compile(
    r"\b(haan|nahi|nahin|bina|andar|chahiye|kuch|teekha|meetha|mujhe|khana|khane|karo|wala|aur|hai|"
    r"mangwa|mangao|liye|logon|isko|raat)\b",
    re.IGNORECASE,
)


def redact(data: dict) -> dict:
    """The browser never needs the confirmation id; code holds it."""
    return {
        k: ("(held by the app)" if k == "confirmation_id" and v else v) for k, v in data.items()
    }


class Turn:
    """One user message. `emit` sends events to the browser; `state` persists between turns."""

    def __init__(self, session, llm, state: dict, emit):
        self.session, self.llm, self.state, self.emit = session, llm, state, emit
        self.text: list[str] = []
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0, "llm_calls": 0, "model": ""}
        self.tool_calls = 0
        self.asked = False

    def say(self, text: str, stream: bool = True) -> None:
        if not text:
            return
        if self.text:
            text = "\n" + text
        self.text.append(text)
        if stream:
            self.emit("text_delta", {"text": text})

    async def tool(self, name: str, arguments: dict) -> dict:
        self.tool_calls += 1
        call_id = f"t{self.tool_calls}"
        self.emit(
            "tool_start",
            {
                "id": call_id,
                "name": name,
                "args": redact(arguments),
                "summary": trace.describe(name, arguments),
            },
        )
        result = await mcp_client.call(self.session, name, arguments)
        self.emit(
            "tool_end",
            {
                "id": call_id,
                "name": name,
                "ok": bool(result.get("ok")),
                "summary": trace.outcome(name, result),
                "result": redact(result),
            },
        )
        if result.get("cart") and name != "preview_order":
            self.emit("cart", result["cart"])
        return result

    async def confirm(self) -> None:
        """The user said yes to the pending preview. No model is involved."""
        hinglish = self.state.get("hinglish", False)
        pending = self.state.pop("pending")
        result = await self.tool("place_order", {"confirmation_id": pending["confirmation_id"]})
        if result["ok"]:
            self.state.pop("said", None)
            self.say(trace.placed_text(result, hinglish))
            self.emit("order_status", result["order"])
        elif result["error_code"] == "SECOND_CONFIRMATION_REQUIRED":
            self.state["pending"] = {**pending, "confirmation_id": result["confirmation_id"]}
            self.emit("preview", {**pending["preview"], "second": True})
            self.say(trace.second_confirmation_text(result["total"], hinglish))
        else:
            self.say(f"I could not place the order. {result['message']}")

    async def respond(self, message: str, history: list[dict], me: dict, orders: list) -> None:
        # A new message that is not a "yes" withdraws any pending confirmation.
        self.state.pop("pending", None)
        self.state["hinglish"] = bool(HINGLISH.search(message))
        said = constraints.merge(self.state.get("said"), constraints.extract(message))
        self.state["said"] = said
        cart = (await mcp_client.call(self.session, "view_cart", {})).get("cart")
        language = "Hinglish" if self.state["hinglish"] else "English"
        state = state_block(me, cart, self.state.get("last_search", []), orders, language)
        messages = [{"role": "system", "content": f"{SYSTEM}\n{state}"}, *history]
        messages.append({"role": "user", "content": message})

        exclude = {"place_order"}  # the model is never given this tool
        if not CANCEL_WORDS.search(message):
            exclude.add("cancel_order")
        tools = await mcp_client.llm_tools(self.session, exclude)
        allowed = {t["function"]["name"] for t in tools}
        may_ask = not self.state.get("asked")  # never two questions in a row
        preview = None

        for _ in range(MAX_STEPS):
            offered = tools + ([ASK_USER] if may_ask else [])
            reply = await self._model(messages, offered)
            if not reply.tool_calls:
                break
            messages.append(reply.message())
            for call in reply.tool_calls:
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    args = {}
                if name == "ask_user" and may_ask and not preview:
                    self._ask(args)
                    return
                if name not in allowed:
                    result = {"ok": False, "message": f"The tool {name} is not available."}
                else:
                    args = constraints.apply(name, args, said, me.get("default_budget"))
                    result = await self.tool(name, args)
                if name == "search_restaurants" and result.get("ok"):
                    self.state["last_search"] = compact_search(result)
                if name in CART_CHANGING and result.get("ok"):
                    preview = None  # any earlier preview is now out of date
                if name == "preview_order" and result.get("ok"):
                    preview = result
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )
            if preview:
                break  # the code writes the summary and asks for the yes
        self.state["asked"] = False
        if preview:
            self._offer(preview)
        elif not self.text:
            self.say("Sorry, I could not finish that. Could you say it a different way?")

    async def _model(self, messages, tools):
        started = False
        async for piece in self.llm.stream(messages, tools):
            if isinstance(piece, str):
                if not started and self.text:
                    piece = "\n" + piece
                started = True
                self.text.append(piece)
                self.emit("text_delta", {"text": piece})
            else:
                self.usage["prompt_tokens"] += piece.prompt_tokens
                self.usage["completion_tokens"] += piece.completion_tokens
                self.usage["llm_calls"] += 1
                self.usage["model"] = piece.model
                return piece

    def _ask(self, args: dict) -> None:
        question = str(args.get("question") or "What would you like to eat?")
        options = [str(o) for o in args.get("options") or []][:4]
        self.say(question + ("\n" + "\n".join(f"• {o}" for o in options) if options else ""))
        self.asked = self.state["asked"] = True
        self.emit("question", {"question": question, "options": options})

    def _offer(self, preview: dict) -> None:
        card = {
            k: preview[k] for k in ("cart", "address", "expires_at", "requires_second_confirmation")
        }
        self.state["pending"] = {"confirmation_id": preview["confirmation_id"], "preview": card}
        self.say(trace.preview_text(preview, self.state["hinglish"]))
        self.emit("preview", card)
