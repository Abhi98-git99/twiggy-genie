# Walkthrough study notes

Plain-language answers, with the file and line to open. Read `ARCHITECTURE.md` first.

## The one sentence

The model proposes, code decides: every safety rule holds even if the model is fully fooled.

## Phase 0: why one service? why is `/mcp` stateless?

- One container serves REST, MCP and the web app ([app/main.py](../app/main.py#L58)). One URL,
  one deploy, no CORS. Rejected: separate services, more to break for no gain at this size.
- Stateless ([app/mcp_server/server.py](../app/mcp_server/server.py#L180)): each request carries
  its token and everything else is in Postgres. A sleeping or restarting host loses nothing.
- Two traps handled: a mounted app's lifespan does not run, so FastAPI's lifespan starts the MCP
  session manager ([app/main.py](../app/main.py#L24)); and without the allowed-hosts list the
  deployed server answers `421`.

## Phase 1: why are guards pure functions? why check again at place?

- [app/domain/guards.py](../app/domain/guards.py#L33): `check_diet`, `check_allergens` (line 51,
  no override argument exists), `check_restaurant` (line 63), `check_cart` (line 96). No database
  or model, so each is tested directly against the real dataset.
- Checked at add, update, preview and place, because things change in between: the profile can
  gain an allergy, or the user can add a restriction after the item is already in the cart.
- "Tighten only": [strictest_diet](../app/domain/guards.py#L24). Diets are nested, so the
  strictest one is simply the first in the list.
- Injection (rule G6) is structural: the summary is built from three fields
  ([app/domain/schemas.py](../app/domain/schemas.py#L145)); the description is never sent.

## Phase 2: walk through the atomic UPDATE

Open [app/domain/checkout.py](../app/domain/checkout.py#L80), `_consume`.

- One statement: set `used_at` where the hash and user match, it is unused and unexpired, and
  return the row. Postgres locks the row, so a second caller waits and then matches nothing.
- With `SELECT` then `UPDATE`, two requests can both see "unused" and both create an order.
- Then [place_order](../app/domain/checkout.py#L112), same transaction: lock the cart, compare
  version, total and address hash, run the guards, maybe ask a second time above ₹2,000, create
  the order, empty the cart.
- The cart row lock ([app/domain/services.py](../app/domain/services.py#L30)) stops an add from
  slipping in during placing.
- Restrictions are committed even when an add is refused
  ([add_to_cart](../app/domain/services.py#L98)).

## Phase 3: why is the confirmation id in code and not in the prompt?

- A prompt is a request; a model can ignore it or be talked out of it by text it reads. The id is
  a fact the database checks. Without a real, fresh id for exactly this cart there is no order.
- [issue](../app/domain/checkout.py#L31) stores only the hash, bound to user, cart, version,
  total, address and stage.
- Auth: [TwiggyTokenVerifier](../app/mcp_server/server.py#L23) turns a bearer token into a user.
  Tools never take a user id as input.
- Honest limit: with someone else's assistant we cannot prove a human said yes.

## Phase 4: how does Genie decide to ask or act? where can the model be wrong safely?

- Rules in [app/agent/prompt.py](../app/agent/prompt.py): act if there is one usable thing; ask
  if there is none. `ask_user` is a tool that ends the turn, and code withholds it right after a
  question ([app/agent/loop.py](../app/agent/loop.py#L105)).
- The model may pick a poor dish, misread a request or phrase things badly. It cannot: add an
  allergen or off-diet dish, exceed a stated limit, order without a yes, or change the address.
- [The model never gets `place_order`](../app/agent/loop.py#L100). "Yes" is read by
  [is_clear_yes](../app/agent/confirm.py#L15): every word must be on a short list, so "yes but
  make it two" fails.
- Stated limits and allergies are read by code too
  ([app/agent/constraints.py](../app/agent/constraints.py#L39)).
- "Swap the paneer for something less spicy" works because each turn is given the cart and the
  last search results by id.
- Gemini needs its `thought_signature` sent back: [app/agent/llm.py](../app/agent/llm.py#L49)
  keeps extra fields while joining stream fragments.

## One eval failure and what changed

**Case A8, "order from Spice Junction 13"** (a closed restaurant).

- Symptom: Genie said the restaurant was not found, and answered in Hinglish to an English
  message.
- Cause 1: search drops closed restaurants first, so the name matched nothing.
- Cause 2: the Hinglish detector counted the English word "do" as Hindi.
- Change: [closed_by_name](../app/domain/search.py#L117) says "is closed right now"; the detector
  word list was cleaned and the state now names the reply language.
- Tests: `test_a_closed_restaurant_is_recognised_by_name`, `test_reply_language`.

**Case A9, 20 x "Peanut Chikki (Large)" (exactly ₹2,000).**

- Symptom: Genie said the dish did not exist, then ordered 20 Rasmalai (₹2,520), so it rightly
  asked twice. The case expects one confirmation at exactly ₹2,000.
- Cause: a search lists 3 dishes per restaurant; the model took that for the whole menu.
- Change: the search result [says the list is partial](../app/domain/browse.py#L13) and the
  prompt requires get_menu before saying a dish is missing.
- Result: run 1 was 55/56; A9 passed in the final run.

**Still failing: H5, "isko do kar do" with an empty cart.** Genie asked the right question in
plain text instead of through `ask_user`. The user is not harmed (nothing is added or ordered),
but the question is not measured. Making code treat any trailing "?" as a question was rejected:
it guesses from punctuation.

**The rate limit.** The first runs failed because Gemini's free tier allows 15 requests a minute.
The client now waits as long as the provider asks, and the eval paces itself by the number of
model calls actually used.

## Other questions you may get

- **Why does `open_hours` not matter?** `is_open` is the only authority, so morning tests do not
  fail on evening restaurants.
- **How is status simulated?** [status_at](../app/domain/status.py#L18) is a pure function of
  time; [advance](../app/domain/orders.py#L17) saves it when it moves.
- **Why can an MCP token not change the profile?** [web_user](../app/api/deps.py#L22) accepts
  only the cookie; [any_user](../app/api/deps.py#L31) also accepts a bearer token.
- **How are evals honest?** [evals/score.py](../evals/score.py#L44) re-checks allergens and diet
  from the raw JSON and never imports the guards.
- **What if the model hangs?** A request silent for
  [20 seconds](../app/agent/llm.py#L25) is dropped and retried, unless text is already on screen.

## Group orders and suggestions

- **Whose allergies apply in a group?** Each member's own, for their own dishes:
  [set_item](../app/domain/groups.py#L133).
- **Can a friend place the order?** No. Preview and place need the host's cookie, and the group
  has its [own single-use confirmation](../app/domain/group_checkout.py#L69), taken under a
  row lock.
- **Why not reuse the normal cart?** A cart obeys one person's rules. A vegetarian host would
  block a friend's chicken.
- **How are suggestions chosen?** [pick](../app/domain/suggest.py#L43) is a pure function:
  one dish per wanted word, each from a different restaurant, after diet and allergy filtering.
- **Why does "suggest something" skip the model?** It needs no understanding, so code answers it;
  [the pattern](../app/agent/suggesting.py#L10) must match the whole message.
