# Progress

A new session can continue from this file together with `docs/BUILD_PROMPT.md`.

## Status
<!-- status:start -->
| Phase | Percent | Note |
|---|---|---|
| 0 Skeleton, live | 100 | live; Inspector lists and calls tools on the public URL |
| 1 Data, domain, guards | 100 | |
| 2 Auth, carts, orders, REST | 100 | |
| 3 MCP server | 100 | smoke test and Inspector order pass on the live URL |
| 4 Genie and evals | 100 | final eval 55/56, 0 violations |
| 5 Web app | 100 | desktop and mobile browser tests pass on the live URL |
| 6 Bonus and hardening | 100 | Hinglish, voice, headers, rate limits |
| 7 Final evals and docs | 100 | eval saved, README table, fresh clone passes in CI |
| 9 Extra: group orders | 100 | browser test passes live on desktop and mobile |
| 10 Extra: suggestions | 100 | live with weather, fetched by the browser |
<!-- status:end -->

## Where things are
- Live: https://twiggy-genie-sygr.onrender.com (MCP at `/mcp`). Render deploys `main`.
- `twiggy-genie.onrender.com` (without the suffix) is somebody else's app.
- Local: virtualenv `.venv312`, Postgres cluster `.pgdata` on port 55432, `scripts/devserver.sh`.

## Gate outputs (26 December 2026)

Unit and integration tests, local (`pytest -q`):

```
111 passed in 76.98s
```

Smoke test on the live URL (`python -m scripts.mcp_smoke`, commit 63104c3):

```
PASS health: {"ok":true,"app":"twiggy-genie","commit":"63104c3"}
PASS a bad token gets 401
PASS 9 tools listed
PASS search finds safe spicy dishes
PASS get_menu returns all 25 dishes
PASS peanut dish refused
PASS non-veg dish refused
PASS add D0001
PASS cart total is 343
PASS preview gives a confirmation id
PASS a made-up id is refused
PASS order placed
PASS the id works only once
PASS track_order
PASS cancel_order
PASS above ₹2,000 asks a second time
PASS the second confirmation places it
PASS no injected text in any result
Smoke test passed.
```

MCP Inspector CLI 2.20.0 against the live URL (`inspector.yml`, run 51914881466; it did not
install on the development machine, so it runs in GitHub Actions):

```
add_to_cart  -> ok, "Added 1 x Mysore Masala Dosa."
preview_order -> ok, confirmation_id issued
place_order  -> ok, "Order #7 placed."
track_order  -> ok, "Order #7 is PLACED."
cancel_order -> ok, "Order #7 cancelled."
Inspector order passed: order 7 placed, tracked and cancelled.
```

Playwright against the live URL (installed Edge):

```
ok 1 [mobile]  › sign up, chat, confirm and follow the order (2.0m)
ok 1 [desktop] › sign up, chat, confirm and follow the order (1.4m)
```

One earlier desktop run failed: no preview within 60 s. Gemini was stalling (three one-word
calls took 4.5 s, 6.9 s and 32 s; a later one timed out at 60 s). The model timeout went from
45 s to 20 s with a retry (`tests/test_llm_fallback.py`), and the run on c40aecd passed.

CI (run 51914700698): jobs `test` and `fresh-clone` passed. `fresh-clone` builds the
Dockerfile from a clean checkout, starts it on an empty database and runs the smoke test.

Final eval (`python -m evals.run --base-url <live> --concurrency 1 --rpm 10 --out final`):

```
run 1 (c40aecd):  55/56, 0 violations, 0 errors; failed A9
final (f1d0843):  55/56, 0 violations, 0 errors; failed H5
```

Last check on the deployed code (commit 7734a9b): smoke test passed, Inspector order passed
(run 51925547661), CI passed (run 51925411950), Playwright desktop and mobile passed. The first
mobile attempt failed with `ERR_CONNECTION_RESET` while the host returned 502; it recovered
within a minute and the rerun passed, with 24 of 24 health checks at 200.

The `phase-0` to `phase-7` tags all point at 7e18d30, where every gate was checked.

Added after the tags (group orders, suggestions, cart refusal message): 133 tests pass locally;
on the live URL the smoke test, chat ordering, group orders and cart buttons pass in the browser
(desktop and mobile), and suggestions show the weather. The eval was not run again.

## Known problems
- Open-Meteo answers 429 to Render, so only the web page shows weather, not `suggest something`.
- The host returned 502 once, for under a minute. Render's logs were not reachable to explain it.
- Eval case H5 fails: the question is asked as text, not through `ask_user`.
- Gemini free tier: 15 requests per minute. A chat turn uses 2 to 4. Backup model: `gemini-3.5-flash-lite` (`LLM_FALLBACK_*`). It is also Google, so a Google outage stops both.
- Gemini sometimes stalls on one request; it is retried after 20 s, so a reply can be slow.
- This machine: Quick Heal hangs `pip`; wheels were unpacked into `.venv312` by a script.
- This network's DNS refuses the Neon hostname; set `PGHOSTADDR` to reach it from here.
