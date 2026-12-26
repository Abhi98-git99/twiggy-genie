"""Tests use their own database (TEST_DATABASE_URL), never the one in .env."""

import asyncio
import os
import sys

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://twiggy@127.0.0.1:55432/twiggy_test"
)
os.environ["BASE_URL"] = "http://localhost:8000"
os.environ["PUBLIC_HOST"] = ""
os.environ["RENDER_EXTERNAL_URL"] = ""
os.environ["SIM_SPEED"] = "1"
os.environ["LLM_API_KEY"] = "test"
os.environ["LLM_FALLBACK_API_KEY"] = ""
os.environ["WEATHER_URL"] = ""  # tests never call the weather service

import socket  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402

from app.domain.catalogue import from_json  # noqa: E402

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture(scope="session")
def catalogue():
    return from_json()


@pytest.fixture(scope="session")
def dsn():
    return os.environ["DATABASE_URL"]


@pytest.fixture(scope="session")
def server():
    """The real app as a separate process, migrated and seeded, on a free port."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "PORT": str(port), "BASE_URL": base_url, "EVAL_TOKENS_PER_MINUTE": "1000"}
    root = Path(__file__).resolve().parents[1]
    log = (root / "server-test.log").open("w")
    process = subprocess.Popen(
        [sys.executable, "-m", "app"], cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT
    )
    try:
        for _ in range(150):
            if process.poll() is not None:
                raise RuntimeError("server stopped; see server-test.log")
            try:
                if httpx.get(f"{base_url}/api/health", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.2)
        else:
            raise RuntimeError("server did not start; see server-test.log")
        yield base_url
    finally:
        process.terminate()
        process.wait(timeout=20)
        log.close()
