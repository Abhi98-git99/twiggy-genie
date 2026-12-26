"""One streaming chat call against any OpenAI-compatible endpoint, with retry and fallback."""

import asyncio
import logging
import random
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import httpx
import openai

from app.config import settings

log = logging.getLogger("genie.llm")

RETRYABLE = (
    openai.RateLimitError,
    openai.InternalServerError,
    openai.APIConnectionError,  # includes timeouts
    httpx.TransportError,  # a stall in mid-stream is raised unwrapped
)
BACKOFF_SECONDS = (2, 6, 14)
MAX_WAIT = 30
TIMEOUT_SECONDS = 20  # normal replies take 1-6 s; a stalled request is retried

# Which provider new messages start with. It moves only when one hits its rate limit, so we
# stay on the backup until the backup is limited too. A restart goes back to the main one.
_preferred = 0


@dataclass
class Reply:
    text: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    extra: dict = field(default_factory=dict)  # provider fields that must be sent back
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""

    def message(self) -> dict:
        """The assistant message, unmodified, extra fields included (Gemini needs them)."""
        message = {"role": "assistant", "content": self.text or None, **self.extra}
        if self.tool_calls:
            message["tool_calls"] = self.tool_calls
        return message


def add_tool_delta(calls: list[dict], delta: dict) -> None:
    """Merge one streamed fragment. Some providers send `index`, Gemini sends only whole calls."""
    index, call_id = delta.pop("index", None), delta.get("id")
    call = None
    if index is not None:
        call = next((c for c in calls if c.get("_index") == index), None)
    elif call_id:
        call = next((c for c in calls if c.get("id") == call_id), None)
    elif calls:
        call = calls[-1]
    if call is None:
        call = {"type": "function", "function": {"name": "", "arguments": ""}, "_index": index}
        calls.append(call)
    function = delta.pop("function", None) or {}
    call["function"]["name"] = function.get("name") or call["function"]["name"]
    call["function"]["arguments"] += function.get("arguments") or ""
    call.update({key: value for key, value in delta.items() if value is not None})


def for_provider(messages: list[dict], base_url: str) -> list[dict]:
    """Gemini requires its signatures back on tool calls, whichever Gemini model it is.
    Other providers reject fields they do not know."""
    if "generativelanguage.googleapis.com" in base_url:
        return messages
    return without_extras(messages)


def without_extras(messages: list[dict]) -> list[dict]:
    """Another provider rejects the first one's private fields."""
    clean = []
    for message in messages:
        message = {k: v for k, v in message.items() if k != "extra_content"}
        if "tool_calls" in message:
            message["tool_calls"] = [
                {k: v for k, v in call.items() if k != "extra_content"}
                for call in message["tool_calls"]
            ]
        clean.append(message)
    return clean


class LLM:
    """A new instance per turn. It starts where the last rate limit left things."""

    def __init__(self):
        self.providers = [(settings.llm_api_key, settings.llm_base_url, settings.llm_model)]
        if settings.llm_fallback_api_key:
            self.providers.append(
                (
                    settings.llm_fallback_api_key,
                    settings.llm_fallback_base_url,
                    settings.llm_fallback_model,
                )
            )
        self.current = _preferred % len(self.providers)
        self.switched = False  # at most one change of provider per request

    async def stream(self, messages: list[dict], tools: list[dict]) -> AsyncIterator[str | Reply]:
        """Yields text fragments as they arrive, then the complete Reply."""
        global _preferred
        attempt = 0
        self.switched = False
        while True:
            key, base_url, model = self.providers[self.current]
            reply = Reply(model=model)
            try:
                client = openai.AsyncOpenAI(
                    api_key=key, base_url=base_url, max_retries=0, timeout=TIMEOUT_SECONDS
                )
                async with client:
                    chunks = await client.chat.completions.create(
                        model=model,
                        messages=messages
                        if self.current == 0
                        else for_provider(messages, base_url),
                        tools=tools,
                        temperature=0.2,
                        stream=True,
                        stream_options={"include_usage": True},
                    )
                    async for chunk in chunks:
                        if text := _collect(chunk, reply):
                            yield text
                for call in reply.tool_calls:
                    call.pop("_index", None)
                yield reply
                return
            except RETRYABLE as error:
                log.warning("LLM %s failed: %s", model, type(error).__name__)
                if reply.text:
                    raise  # part of the answer is already on screen; do not repeat it
                if attempt < len(BACKOFF_SECONDS) and not _give_up_early(error, self):
                    await asyncio.sleep(wait_for(error, attempt) + random.random())
                    attempt += 1
                elif not self.switched and len(self.providers) > 1:
                    self.current = (self.current + 1) % len(self.providers)
                    self.switched, attempt = True, 0
                    # A stall or a server error moves only this request, not later ones.
                    if isinstance(error, openai.RateLimitError):
                        _preferred = self.current
                else:
                    raise


def wait_for(error: Exception, attempt: int) -> float:
    """At least our own backoff, and as long as the provider asks for, within reason."""
    response = getattr(error, "response", None)
    asked = re.search(r"retry in ([\d.]+)s", response.text) if response is not None else None
    return min(MAX_WAIT, max(BACKOFF_SECONDS[attempt], float(asked[1]) if asked else 0))


def _give_up_early(error: Exception, llm: LLM) -> bool:
    """A rate limit with another provider available: switch at once rather than wait."""
    can_switch = not llm.switched and len(llm.providers) > 1
    return isinstance(error, openai.RateLimitError) and can_switch


def _collect(chunk, reply: Reply) -> str:
    if chunk.usage:
        reply.prompt_tokens = chunk.usage.prompt_tokens or 0
        reply.completion_tokens = chunk.usage.completion_tokens or 0
    if not chunk.choices:
        return ""
    delta = chunk.choices[0].delta.model_dump(exclude_unset=True)
    for fragment in delta.pop("tool_calls", None) or []:
        add_tool_delta(reply.tool_calls, fragment)
    text = delta.pop("content", None) or ""
    delta.pop("role", None)
    reply.extra.update({k: v for k, v in delta.items() if v is not None and k == "extra_content"})
    reply.text += text
    return text
