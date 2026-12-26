import { api, type Cart } from "../api";

type Props = { cart: Cart | null; onCart: (cart: Cart) => void; onCleared: () => void };

export function CartPanel({ cart, onCart, onCleared }: Props) {
  if (!cart) return <p className="text-muted">Loading your cart…</p>;
  const { constraints } = cart;

  async function setQuantity(dishId: string, quantity: number) {
    const result = await api<{ cart: Cart }>(`/api/cart/items/${dishId}`, "PATCH", { quantity });
    onCart(result.cart);
  }

  async function clear() {
    onCart((await api<{ cart: Cart }>("/api/cart", "DELETE")).cart);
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
                    aria-label={`One less ${item.name}`}
                    onClick={() => setQuantity(item.dish_id, item.quantity - 1)}
                  >
                    −
                  </button>
                  <span className="tabular-nums">{item.quantity}</span>
                  <button
                    className="btn-quiet !min-h-8 !px-3"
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
      {(cart.items.length > 0 || constraints.max_total) && (
        <button className="btn-quiet mt-3" onClick={clear}>
          Clear cart and limits
        </button>
      )}
    </div>
  );
}
