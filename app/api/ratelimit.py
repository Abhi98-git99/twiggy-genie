"""A small in-memory sliding window. Enough for one process."""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_hits: dict[str, deque[float]] = defaultdict(deque)


def check(key: str, per_minute: int) -> None:
    now = time.monotonic()
    window = _hits[key]
    while window and window[0] < now - 60:
        window.popleft()
    if len(window) >= per_minute:
        raise HTTPException(
            429, "Too many requests. Try again in a minute.", headers={"Retry-After": "60"}
        )
    window.append(now)


def client_ip(request: Request) -> str:
    # Render sits behind a proxy; Cloudflare sets CF-Connecting-IP itself.
    header = request.headers.get("cf-connecting-ip")
    return header or (request.client.host if request.client else "unknown")
