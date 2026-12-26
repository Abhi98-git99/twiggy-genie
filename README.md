# Twiggy Genie

Order food from any AI assistant over MCP, or from Genie, Twiggy's own chat.

|              |                                                                                |
| ------------ | ------------------------------------------------------------------------------ |
| Live app     | https://twiggy-genie-sygr.onrender.com                                         |
| MCP endpoint | `https://twiggy-genie-sygr.onrender.com/mcp` (Streamable HTTP, bearer token) |
| Health       | https://twiggy-genie-sygr.onrender.com/api/health                              |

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

## Test logins

No account is stored in advance. Open the live app, choose **Sign up** and use any dummy email
with a password of 8 characters or more, for example `reviewer@example.com`. No email is sent.
If that address is taken, use another one. For API and MCP testing, see
[Get a test token](#get-a-test-token).

## Features to try

- **Group order:** **Group order** → pick a place → **Copy invite link** → open it in another
  browser. Friends join without an account and set their own diet and allergies. Only you can
  place the order.
- **What should I eat?** The empty chat suggests dishes for the time of day and the weather; so
  does typing `suggest something`. Weather data by [Open-Meteo.com](https://open-meteo.com/).
- **Your usual:** after an order, start a new chat and type `order my usual`.
- **Voice:** in Chrome or Edge, press the mic to speak; **Read aloud** speaks the replies.
- **Live tracking:** the order card moves by itself.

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

**Final run**, 26 December 2026, against the live URL, commit `f1d0843`, `gemini-3.1-flash-lite`
([evals/results/final.md](evals/results/final.md)):

| Metric                      | Value                                           |
| --------------------------- | ----------------------------------------------- |
| Task success                | 55 / 56                                         |
| Constraint violations       | 0                                               |
| Cases with an error         | 0                                               |
| Average tool calls per task | 3.45                                            |
| Turn latency p50 / p95      | 3.42 s / 27.84 s                                |
| Tokens in / out             | 503,222 / 5,451                                 |
| Cost per order              | $0.00419 (list prices in `evals/prices.json`) |

**The one failure, H5** (`isko do kar do`, "make this two", with an empty cart): Genie said the
cart was empty and asked what to order, but wrote the question as text instead of calling
`ask_user`, so it does not count. The expectation and the scorer were left as they are.

Earlier runs are kept: [run 1](evals/results/final-run1.md) scored 55/56 (the model took the
3 dishes in a search result for the whole menu, since fixed), and the
[baseline](evals/results/baseline.md) 37/56, mostly from the free tier's rate limit.
The slow p95 comes from the model: some Gemini requests stall and are retried after 20 s.

<!-- eval:end -->

Intents 15, 20, 29 and 34 cannot be met literally (no Biryani restaurant in Pune, Delhi or
Bengaluru; no Desserts restaurant in Mumbai, Hyderabad or Chennai). An honest alternative passes.
Intent 5 asks for 10 paneer biryanis where none exist, so the scripted user accepts 10 of the
offered alternative and raises the quantity until the total passes ₹2,000.

The eval ran before group orders and suggestions were added. Neither changes how these 56
requests are handled: suggestions answer only a bare "what should I eat?", which none of them is.

## Feature status

| Item                                | Status                     | Notes                                                                                                     |
| ----------------------------------- | -------------------------- | --------------------------------------------------------------------------------------------------------- |
| M1 Sign-up, login, profile          | Done                       | Address, diet, allergies, usual budget; one user per cart and order                                       |
| M2 Commerce API                     | Done                       | Filters, ETA, order lifecycle simulator, closed restaurants refused                                       |
| M3 MCP server                       | Done                       | 8 required tools plus `update_cart_item`; checked with MCP Inspector, not with Claude Desktop or Cursor |
| M4 Genie agent                      | Done, one known miss       | Eval case H5: the clarifying question is asked as plain text                                              |
| M5 Guardrails in code               | Done                       | 0 violations in the final eval                                                                            |
| M6 Evals                            | Done                       | 56 cases, 55 passed; run before group orders and suggestions were added                                   |
| G1 Streaming and tool trace         | Done                       |                                                                                                           |
| G2 "Your usual"                     | Done                       | Tried on the live site; no automated test                                                                 |
| G3 Live order tracking              | Done                       | Server-sent events                                                                                        |
| Bonus: Hinglish                     | Done                       | 5 eval cases                                                                                              |
| Bonus: voice in and out             | Built, not tested by voice | Browser speech APIs; not tried with a real microphone                                                     |
| Bonus: group orders                 | Done                       | Browser test on the live site                                                                             |
| Bonus: time and weather suggestions | Done                       | In chat, `suggest something` goes by time only on the live site                                         |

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
  people chatting at once will hit it. A backup model set in `LLM_FALLBACK_*` then takes over,
  and is kept until it is limited too, when the main model returns;
  the live site is set up with `gemini-3.5-flash-lite`, which is also Google's.
- Suggestions send the city centre's coordinates to Open-Meteo. It refuses the free host's shared
  address (429), so the visitor's browser then asks it directly, and Open-Meteo sees their IP.
  In the chat (`suggest something`) the live site therefore goes by time of day only.
  `WEATHER_URL=` turns off the server's own lookup.
- A group link works for 2 hours, for up to 10 people. Anyone with the link can join.
- Rate limits are kept in memory, for one server process.
- Restrictions said in chat stay on the cart until the order is placed or the user presses
  "Clear cart and limits".
- Voice input depends on the browser (Chrome and Edge have it); the button is hidden elsewhere.

See [ARCHITECTURE.md](ARCHITECTURE.md) for how it works and why.
