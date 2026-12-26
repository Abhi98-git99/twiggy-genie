"""A rate limit switches to the fallback; a stalled request is retried."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.agent import llm
from app.agent.llm import LLM, Reply
from app.config import settings

CHUNK = {
    "id": "1",
    "object": "chat.completion.chunk",
    "created": 1,
    "model": "backup",
    "choices": [{"index": 0, "delta": {"role": "assistant", "content": "hello"}}],
}


class Handler(BaseHTTPRequestHandler):
    calls: list[str] = []

    def do_POST(self):
        self.rfile.read(int(self.headers["content-length"]))
        Handler.calls.append(self.path)
        if self.path.startswith("/limited"):
            self.send_response(429)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        if self.path.startswith("/stalls-once") and len(Handler.calls) == 1:
            self.wfile.flush()
            time.sleep(1.5)  # headers sent, then silence
            return
        self.wfile.write(f"data: {json.dumps(CHUNK)}\n\ndata: [DONE]\n\n".encode())

    def log_message(self, *args):
        pass


@pytest.fixture
def providers(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(settings, "llm_base_url", f"{base}/limited")
    monkeypatch.setattr(settings, "llm_fallback_api_key", "test")
    monkeypatch.setattr(settings, "llm_fallback_base_url", f"{base}/backup")
    monkeypatch.setattr(settings, "llm_fallback_model", "backup")
    monkeypatch.setattr(llm, "_preferred", 0)
    Handler.calls = []
    yield
    server.shutdown()


async def test_rate_limited_primary_falls_back(providers):
    pieces = [piece async for piece in LLM().stream([{"role": "user", "content": "hi"}], [])]
    assert pieces[0] == "hello"
    assert isinstance(pieces[-1], Reply) and pieces[-1].model == "backup"
    assert [path.split("/")[1] for path in Handler.calls] == ["limited", "backup"]


async def test_stalled_stream_is_retried(providers, monkeypatch):
    base = settings.llm_base_url.removesuffix("/limited")
    monkeypatch.setattr(settings, "llm_base_url", f"{base}/stalls-once")
    monkeypatch.setattr(llm, "TIMEOUT_SECONDS", 0.5)
    monkeypatch.setattr(llm, "BACKOFF_SECONDS", (0, 0, 0))
    pieces = [piece async for piece in LLM().stream([{"role": "user", "content": "hi"}], [])]
    assert pieces[0] == "hello"
    assert [path.split("/")[1] for path in Handler.calls] == ["stalls-once", "stalls-once"]


def test_a_gemini_backup_keeps_the_signatures():
    call = {"id": "1", "type": "function", "function": {}, "extra_content": {"google": "sig"}}
    messages = [{"role": "assistant", "tool_calls": [call]}]
    gemini = "https://generativelanguage.googleapis.com/v1beta/openai/"
    assert llm.for_provider(messages, gemini) == messages
    other = llm.for_provider(messages, "https://api.groq.com/openai/v1")
    assert "extra_content" not in other[0]["tool_calls"][0]


async def ask() -> str:
    pieces = [piece async for piece in LLM().stream([{"role": "user", "content": "hi"}], [])]
    return pieces[-1].model


async def test_stays_on_the_backup_until_it_is_limited_too(providers, monkeypatch):
    base = settings.llm_base_url.removesuffix("/limited")
    await ask()  # the main one is limited: switch
    Handler.calls = []
    await ask()  # the next message goes straight to the backup
    assert [path.split("/")[1] for path in Handler.calls] == ["backup"]

    monkeypatch.setattr(settings, "llm_base_url", f"{base}/main")
    monkeypatch.setattr(settings, "llm_fallback_base_url", f"{base}/limited")
    Handler.calls = []
    await ask()  # now the backup is limited: back to the main one
    await ask()
    assert [path.split("/")[1] for path in Handler.calls] == ["limited", "main", "main"]
