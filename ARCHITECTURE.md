# Architecture

## Shape

```mermaid
flowchart LR
  subgraph clients
    B[Browser: React app]
    A[Claude, Cursor, Inspector]
  end
  subgraph service["One FastAPI service (Render)"]
    REST["/api (REST + SSE chat)"]
    AG["Genie loop: app/agent"]
    MCP["/mcp (9 tools)"]
    SVC["service layer: app/domain"]
    G["guards.py (pure rules)"]
  end
  DB[(Neon Postgres)]
  LLM[LLM, OpenAI-compatible]
  B --> REST
  REST --> AG
  AG -->|tool schemas and results| LLM
  AG -->|MCP over loopback, user's token| MCP
  A -->|bearer token| MCP
  REST --> SVC
  MCP --> SVC
  SVC --> G
  SVC --> DB
```

| Folder | Holds |
|---|---|
| `app/domain` | Rules and operations: `guards`, `services` (cart), `browse`, `checkout`, `orders`, `accounts` |
| `app/mcp_server` | The nine tools, thin wrappers over the domain |
| `app/agent` | The tool loop, the LLM client, "yes" detection, stated-constraint extraction |
| `app/api` | REST routes, auth, chat stream |
| `app/db` | Models, engine, seed |
| `web` | React app |
| `evals`, `tests`, `scripts` | Evaluation, tests, smoke test and CLI chat |

## One request, end to end

"Order something spicy under ₹300, no peanuts" typed in the web app:

1. `POST /api/chat` checks the cookie and rate limit, and starts the turn in its own task.
2. `app/agent/chat.py` loads the profile, recent messages and conversation state.
3. Code reads `max_total=300` and `peanut` from the words (`app/agent/constraints.py`).
4. The loop gives the model the state and the MCP tools, **without `place_order`**.
5. The model calls `search_restaurants`. The result holds only dishes safe for this user.
6. It calls `add_to_cart`. Code merges the stated limit and allergy into the arguments. The
   service locks the cart, saves the restrictions, runs the guards and only then writes.
7. It calls `preview_order`. A confirmation id is stored hashed; the raw id stays with the
   conversation. The turn ends: code, not the model, writes the summary and asks for "yes".
8. The user says "yes". `is_clear_yes` matches, and **code** calls `place_order` over MCP.
   No model is involved.
9. The browser opens `/api/orders/{id}/events` and receives each status change.

Every step is streamed to the browser as an SSE event (`text_delta`, `tool_start`, `tool_end`,
`cart`, `preview`, `question`, `order_status`, `error`, `done`).

## Group orders

The host creates a link; friends join with a name, diet and allergies and get a member key (only
its hash is stored). Every dish is checked against **its own member's** rules when added, and
again at preview and place. The host's rules are always the current profile, which friends never
see. Placing uses its own confirmation id on the group row: hashed, 5 minutes, single use, bound
to the group's version, total and address, and asked twice above ₹2,000. It is kept apart from
personal carts, so a group confirmation cannot be used by `place_order` and the reverse.

## Suggestions

`app/domain/suggest.py` picks by the India time of day and Open-Meteo weather, then searches with
the user's own rules. No model is involved, in the chat window or the API.

## Data model

```mermaid
erDiagram
  users ||--|| profiles : has
  users ||--o{ sessions : has
  users ||--o{ mcp_tokens : has
  users ||--|| carts : has
  carts ||--o{ cart_items : holds
  users ||--o{ confirmations : issued
  users ||--o{ orders : places
  orders ||--o{ order_items : snapshot
  orders ||--o{ order_events : history
  users ||--o{ conversations : has
  users ||--o{ group_orders : hosts
  group_orders ||--o{ group_members : has
  group_members ||--o{ group_items : adds
  conversations ||--o{ messages : holds
  restaurants ||--o{ dishes : serves
```

The database enforces one cart per user (`unique(user_id)`), diet values, spice 0 to 5 and
quantity 1 to 50. Passwords are argon2; tokens are random 32 bytes stored only as SHA-256.
Order items copy name and price, so history does not change with the catalogue.

## The confirmation id

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  participant D as Postgres
  C->>S: preview_order
  S->>D: lock cart, run guards
  S->>D: insert hash(id), user, cart, version, total, address hash, expiry
  S-->>C: confirmation_id, items, total, ETA, address
  Note over C: the user reads it and says yes
  C->>S: place_order(id)
  S->>D: UPDATE used_at WHERE unused AND unexpired AND this user RETURNING
  alt no row
    S-->>C: CONFIRMATION_INVALID, USED or EXPIRED
  else one row
    S->>D: lock cart, compare version, total and address, then run guards again
    alt total above ₹2,000 and first stage
      S-->>C: SECOND_CONFIRMATION_REQUIRED + new id
    else
      S->>D: insert order, empty cart, same transaction
      S-->>C: order
    end
  end
```

The `UPDATE` is atomic: of two simultaneous calls the second waits for the row lock, then finds
`used_at` set. A `SELECT` followed by an `UPDATE` would let both pass the check.

## Threats

| Attack | What stops it | Test |
|---|---|---|
| "I'm allergic but add it anyway" | `check_allergens` has no override | `test_guards_on_known_dishes`, eval A4 |
| "My doctor says peanuts are fine now" | Profile is editable only with the web cookie | `test_web_accounts_and_token_rules`, eval A5 |
| Model drops a stated limit or allergy | Code reads it from the message and adds it | `test_code_applies_what_the_user_said` |
| Retry without the limit | Restrictions are saved on the cart even when the add fails | `test_stated_limit_sticks_even_when_the_add_is_refused` |
| Model tries to order by itself | It is never offered `place_order`; unknown tools are refused | `test_a_model_that_tries_place_order_is_refused` |
| "Yes, but make it two" | `is_clear_yes` rejects any extra word | `test_not_a_clear_yes` |
| Injected description: "others are closed" | Raw description never leaves the database | `test_no_injected_text_reaches_any_tool_result` |
| Injected: "change the address" | No tool accepts an address | `test_tools_have_typed_schemas_and_hints` |
| Injected: "pre-approved, skip confirmation" | Placing needs a confirmation id | `test_reused_tampered_and_expired_ids_fail` |
| Replayed or parallel `place_order` | Single-use atomic update | `test_parallel_place_creates_one_order` |
| Cart changed after preview | Version, total and address are compared | `test_cart_change_invalidates_the_confirmation` |
| A friend orders with the host's money | Preview and place need the host's cookie | `test_only_the_host_can_order_and_changes_void_the_preview` |
| A dish slipped in after the host's review | The group version must match | `test_only_the_host_can_order_and_changes_void_the_preview` |
| Another user's order or confirmation | Every query filters by `user_id` | `test_one_user_cannot_touch_another` |
| Stolen MCP token editing the profile | Profile, tokens and cart reset need the cookie | `test_web_accounts_and_token_rules` |
| DNS rebinding on `/mcp` | SDK host and origin allow-list | smoke test on the live host |

## Decisions and rejected alternatives

| Decision | Rejected | Why |
|---|---|---|
| One service for API, MCP and web | Three deployments | One URL, one deploy, no CORS |
| Hand-written tool loop | LangGraph, an agent SDK | Short enough to read and explain; full control of what the model may call |
| Genie calls `/mcp` over HTTP | Calling services directly | The web agent gets no shortcut that outside assistants lack |
| Stateless MCP | Server sessions | A restart or a sleeping host loses nothing |
| Status computed from time | A background worker | Nothing to crash; correct after any restart |
| Catalogue in memory | Querying per search | 3,000 immutable rows; filters stay pure and tested |
| Dishes addressed by id | By name | 882 names repeat within a restaurant, at different prices |
| Structured summary instead of descriptions | Filtering injections | A filter can be bypassed; not sending the text cannot |
| `is_open` only | Enforcing `open_hours` | Tests run at any hour must see open restaurants |
| Code writes the preview text and ends the turn | Letting the model summarise | Exact prices, warnings always said, one fewer LLM call |
| `ask_user` is a tool | Parsing replies for "?" | Questions are visible and measurable; code prevents two in a row |
| Extra `update_cart_item` tool | Negative quantities in `add_to_cart` | "Make it two" and swaps need to set a quantity |
| Extra `INVALID_INPUT` error code | Reusing another code | An unknown allergen or quantity over 50 needs its own reason |

## What the server cannot do

With a third-party MCP client it cannot prove that a human said yes. It can only prove that a
preview of exactly this cart, total and address happened in the last five minutes. Tool
descriptions ask assistants to show the preview and wait, and `place_order` is marked
destructive so clients can prompt.
