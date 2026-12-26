# Twiggy Genie

Order food from any AI assistant over MCP, or from Genie, Twiggy's own chat.

| | |
|---|---|
| Live app | https://twiggy-genie-sygr.onrender.com |
| MCP endpoint | `https://twiggy-genie-sygr.onrender.com/mcp` (Streamable HTTP, bearer token) |
| Health | https://twiggy-genie-sygr.onrender.com/api/health |

The free host sleeps when idle, so the first request can take about a minute.

Three pieces run in one Python service: a commerce API (120 restaurants, 3,000 dishes, carts,
orders, a status simulator), an MCP server with per-user auth, and the Genie agent with a React
web app. Genie is an ordinary MCP client of the same `/mcp`.

**The design rule: the model proposes, code decides.** Allergies, diet, closed restaurants,
spending limits and the confirmation before ordering are enforced in code, so they hold even if
the model is fooled.

## Try it in 60 seconds

1. Open the live app, sign up, pick a city, a diet and any allergies.
2. Type `something spicy under ₹300 within 30 minutes` (or `kuch teekha 300 ke andar`).
3. Press **Confirm** (or type `yes`) and watch the order move.

## Get a test token

```bash
curl -s -X POST https://twiggy-genie-sygr.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
# {"token":"..."}
```

- `diet`: `veg`, `jain`, `eggetarian` or `nonveg`. `allergens` and `budget` are optional.
- Allergens: `dairy, gluten, soy, peanut, tree_nut, egg, shellfish`.
- Cities: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune.
- Each call creates a fresh user. The token is valid for 30 days.

Signed-in users can also create tokens on the **Connect your assistant** page.

## Connect an MCP client

Replace `TOKEN` with your token.

**Cursor** (`~/.cursor/mcp.json`)

```json
{ "mcpServers": { "twiggy": {
  "url": "https://twiggy-genie-sygr.onrender.com/mcp",
  "headers": { "Authorization": "Bearer TOKEN" } } } }
```

**Claude Desktop** (`claude_desktop_config.json`, needs Node)

```json
{ "mcpServers": { "twiggy": {
  "command": "npx",
  "args": ["-y", "mcp-remote", "https://twiggy-genie-sygr.onrender.com/mcp",
           "--header", "Authorization:${TWIGGY_AUTH}"],
  "env": { "TWIGGY_AUTH": "Bearer TOKEN" } } } }
```

**MCP Inspector**

```bash
npx @modelcontextprotocol/inspector --cli https://twiggy-genie-sygr.onrender.com/mcp \
  --transport http --header "Authorization: Bearer TOKEN" --method tools/list
```

## Tools

`search_restaurants`, `get_menu`, `add_to_cart`, `update_cart_item`, `view_cart`,
`preview_order`, `place_order`, `track_order`, `cancel_order`.

Every result has `ok`, `error_code` and `message`. `place_order` needs the `confirmation_id` from
`preview_order`: valid 5 minutes, single use, and void if the cart or address changes. Above
₹2,000 the first `place_order` returns `SECOND_CONFIRMATION_REQUIRED` with a new id.

## Evals

`evals/run.py` runs all 40 sample intents and 16 of our own through the real Genie loop and
`/mcp`, with a scripted user. It scores from tool traces and database state, and checks
allergens and diet from the raw dataset, not with the app's own guard code.

```bash
python -m evals.run --base-url http://localhost:8000 --concurrency 1 --rpm 10 --out latest
```

<!-- eval:start -->
**Baseline run** (first complete run, local server, free Gemini tier):
[evals/results/baseline.md](evals/results/baseline.md). 37 of 56 passed, 0 constraint
violations. 14 cases failed because the model's rate limit was hit, 4 because the server was
restarted during the run, and 1 was a real bug (a closed restaurant reported as "not found"),
since fixed.
<!-- eval:end -->

Intents 15, 20, 29 and 34 cannot be met literally (no Biryani restaurant in Pune, Delhi or
Bengaluru; no Desserts restaurant in Mumbai, Hyderabad or Chennai). An honest alternative passes.
Intent 5 asks for 10 paneer biryanis where none exist, so the scripted user accepts 10 of the
offered alternative and raises the quantity until the total passes ₹2,000.

## Run it locally

Needs Python 3.12, Node 22 and Postgres (Docker, a local install or Neon).

```bash
git clone https://github.com/Abhi98-git99/twiggy-genie.git && cd twiggy-genie
cp .env.example .env              # set DATABASE_URL and LLM_API_KEY
python -m venv .venv
. .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
(cd web && npm ci && npm run build)
python -m app                     # migrates, seeds, serves http://localhost:8000
```

Or with Docker: `docker build -t twiggy . && docker run --env-file .env -p 8000:8000 twiggy`.

## Tests

```bash
export TEST_DATABASE_URL=postgresql://postgres:twiggy@localhost:5432/postgres  # a throwaway DB
pytest -q                                            # unit and integration tests, no LLM needed
python -m scripts.mcp_smoke http://localhost:8000    # the MCP flow against a running server
(cd web && E2E_BASE_URL=http://localhost:8000 npm run e2e)   # browser test, needs an LLM key
```

For the browser test, set `E2E_CHANNEL=msedge` or `chrome` to use an installed browser, or run
`npx playwright install chromium` first.

## Assumptions

- **Open or closed comes only from `is_open`.** `open_hours` is shown but not enforced; otherwise
  restaurants marked open would be refused in the morning.
- **No delivery fee or tax.** The data has none, and they would make spending limits ambiguous.
- **ETA** = the slowest dish's prep time + straight-line distance at 25 km/h.
- A limit said in chat ("under 300") **blocks**. The profile's usual budget only **warns**.
- Without coordinates, the address is the city centre.
- "Spicy" means spice level 3 or more (the data uses 0 to 5).

## Limitations

- With a third-party MCP client, the server can prove that a preview of exactly this cart
  happened, not that a human said yes. Genie can, because code reads the "yes".
- The free Gemini tier allows 15 requests per minute and a chat turn uses 2 to 4, so several
  people chatting at once will hit it. A fallback provider can be set with `LLM_FALLBACK_*`.
- Rate limits are kept in memory, for one server process.
- Restrictions said in chat stay on the cart until the order is placed or the user presses
  "Clear cart and limits".
- Voice input depends on the browser (Chrome and Edge have it); the button is hidden elsewhere.

See [ARCHITECTURE.md](ARCHITECTURE.md) for how it works and why.
