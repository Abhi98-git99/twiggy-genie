import { useState } from "react";
import { api, type Cart } from "../api";

type Props = { cart: Cart | null; onCart: (cart: Cart) => void; onCleared: () => void };

export function CartPanel({ cart, onCart, onCleared }: Props) {
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  if (!cart) return <p className="text-muted">Loading your cart…</p>;
  const { constraints } = cart;

  async function setQuantity(dishId: string, quantity: number) {
    setBusy(true);
    try {
      const path = `/api/cart/items/${dishId}`;
      const result = await api<{ ok: boolean; message: string; cart: Cart }>(path, "PATCH", {
        quantity,
      });
      onCart(result.cart);
      // A refusal (a spending limit, a closed restaurant) must be seen, not swallowed.
      setNotice(result.ok ? "" : result.message);
    } catch (error) {
      setNotice((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function clear() {
    onCart((await api<{ cart: Cart }>("/api/cart", "DELETE")).cart);
    setNotice("");
    onCleared();
  }

  const rules = [
    constraints.diet !== "nonveg" && constraints.diet,
    ...constraints.allergens.map((a) => `no ${a.replace("_", " ")}`),
    constraints.max_total && `up to ₹${constraints.max_total}`,
  ].filter(Boolean) as string[];

  return (
    <div data-testid="cart">
      <h2 className="text-lg font-bold">Your cart</h2>
      {rules.length > 0 && (
        <ul className="mt-1 flex flex-wrap gap-1" aria-label="Active rules">
          {rules.map((rule) => (
            <li key={rule} className="rounded-full bg-accent/25 px-2 py-0.5 text-xs font-medium">
              {rule}
            </li>
          ))}
        </ul>
      )}
      {cart.items.length === 0 ? (
        <p className="mt-3 text-sm text-muted">Empty. Ask Genie for something.</p>
      ) : (
        <>
          <p className="mt-2 text-sm text-muted">{cart.restaurant_name}</p>
          <ul className="divide-y divide-line">
            {cart.items.map((item) => (
              <li key={item.dish_id} className="py-2">
                <div className="flex justify-between gap-2">
                  <span>{item.name}</span>
                  <span className="tabular-nums">₹{item.line_total}</span>
                </div>
                <div className="mt-1 flex items-center gap-2">
                  <button
                    className="btn-quiet !min-h-8 !px-3"
                    disabled={busy}
                    aria-label={`One less ${item.name}`}
                    onClick={() => setQuantity(item.dish_id, item.quantity - 1)}
                  >
                    −
                  </button>
                  <span className="tabular-nums">{item.quantity}</span>
                  <button
                    className="btn-quiet !min-h-8 !px-3"
                    disabled={busy}
                    aria-label={`One more ${item.name}`}
                    onClick={() => setQuantity(item.dish_id, item.quantity + 1)}
                  >
                    +
                  </button>
                </div>
              </li>
            ))}
          </ul>
          <p className="flex justify-between border-t border-line pt-2 font-bold">
            <span>Total</span>
            <span className="tabular-nums">₹{cart.total}</span>
          </p>
          <p className="text-sm text-muted">About {cart.eta_minutes} min</p>
          {cart.warnings.map((warning) => (
            <p key={warning} className="mt-1 text-sm text-bad">
              {warning.replace("OVER_BUDGET: ", "")}
            </p>
          ))}
        </>
      )}
      {notice && (
        <p role="alert" className="mt-2 text-sm text-bad">
          {notice}
        </p>
      )}
      {(cart.items.length > 0 || constraints.max_total) && (
        <button className="btn-quiet mt-3" onClick={clear}>
          Clear cart and limits
        </button>
      )}
    </div>
  );
}
