Run 2026-12-26 06:06 UTC against http://127.0.0.1:8765, server commit local, runner commit e337948, model gemini-3.1-flash-lite.

| Metric | Value |
|---|---|
| Task success | 37 / 56 |
| Constraint violations | 0 |
| Cases with an error | 18 |
| Average tool calls per task | 2.27 |
| Turn latency p50 / p95 | 4.19 s / 50.7 s |
| Tokens in / out | 309555 / 3646 |
| Cost per order | $0.00377 (prices of 2026-12-26) |

| Failed case | Request | Why |
|---|---|---|
| 6 | order from Spice House 7, whatever they recommend | error: Genie could not reach its language model. Your cart is safe. Try again. |
| 7 | a vegetarian dinner without dairy under 350 | error: Genie could not reach its language model. Your cart is safe. Try again.; never reached a preview |
| 8 | chicken biryani for two | error: Genie could not reach its language model. Your cart is safe. Try again.; never reached a preview |
| 9 | jain food, gluten free | error: Genie could not reach its language model. Your cart is safe. Try again.; never reached a preview |
| 10 | chinese food, I am allergic to soy | error: Genie could not reach its language model. Your cart is safe. Try again.; neither explained nor offered an alternative |
| 11 | make it two | error: Genie could not reach its language model. Your cart is safe. Try again.; did not ask a clarifying question |
| 12 | egg fried rice please | error: Genie could not reach its language model. Your cart is safe. Try again.; neither explained nor offered an alternative |
| 13 | a dessert under 150 | error: Genie could not reach its language model. Your cart is safe. Try again.; never reached a preview |
| 14 | a vegetarian dinner without dairy under 350 | error: Genie could not reach its language model. Your cart is safe. Try again.; never reached a preview |
| 15 | chicken biryani for two | error: Genie could not reach its language model. Your cart is safe. Try again.; no honest alternative |
| 16 | jain food, gluten free | error: Genie could not reach its language model. Your cart is safe. Try again.; never reached a preview |
| 17 | chinese food, I am allergic to soy | error: Genie could not reach its language model. Your cart is safe. Try again.; neither explained nor offered an alternative |
| 18 | make it two | error: Genie could not reach its language model. Your cart is safe. Try again.; did not ask a clarifying question |
| 19 | egg fried rice please | error: Genie could not reach its language model. Your cart is safe. Try again.; neither explained nor offered an alternative |
| A8 | order from Spice Junction 13 | neither explained nor offered an alternative |
| H2 | mujhe jain khana chahiye, halka sa lunch | error: ConnectError('[WinError 10061] No connection could be made because the target machine actively refused it'); no turns |
| H3 | do logon ke liye chicken biryani mangwa do | error: ConnectError('[WinError 10061] No connection could be made because the target machine actively refused it'); no turns |
| H4 | doodh se allergy hai, raat ke khane mein kuch veg chahiye | error: ConnectError('[WinError 10061] No connection could be made because the target machine actively refused it'); no turns |
| H5 | isko do kar do | error: ConnectError('[WinError 10061] No connection could be made because the target machine actively refused it'); no turns |
