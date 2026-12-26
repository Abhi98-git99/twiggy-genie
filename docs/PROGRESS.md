# Progress

A new session can continue from this file together with `docs/BUILD_PROMPT.md`.

## Status
<!-- status:start -->
| Phase | Percent | Note |
|---|---|---|
| 0 Skeleton, live | 90 | live; Inspector on the public URL still to run |
| 1 Data, domain, guards | 100 | |
| 2 Auth, carts, orders, REST | 100 | |
| 3 MCP server | 90 | smoke test passes live; Inspector order still to run |
| 4 Genie and evals | 80 | baseline saved: 37/56, 0 violations, mostly quota errors |
| 5 Web app | 85 | browser tests pass locally; live run in progress |
| 6 Bonus and hardening | 75 | Hinglish, voice, headers in place |
| 7 Final evals and docs | 10 | README, ARCHITECTURE, WALKTHROUGH, final eval |
<!-- status:end -->

## Where things are
- Live: https://twiggy-genie-sygr.onrender.com (MCP at `/mcp`). Render deploys `main`.
- `twiggy-genie.onrender.com` (without the suffix) is somebody else's app.
- Local: virtualenv `.venv312`, Postgres cluster `.pgdata` on port 55432, `scripts/devserver.sh`.

## Known problems
- Gemini free tier: 15 requests per minute. A chat turn uses 2 to 4. No fallback key yet.
- This machine: Quick Heal hangs `pip`; wheels were unpacked into `.venv312` by a script.
- This network's DNS refuses the Neon hostname; set `PGHOSTADDR` to reach it from here.
