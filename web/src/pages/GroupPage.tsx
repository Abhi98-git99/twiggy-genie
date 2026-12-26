import { useCallback, useEffect, useMemo, useState } from "react";
import { GroupCheckout } from "../components/GroupCheckout";
import { GroupJoin } from "../components/GroupJoin";
import { OrderTracker } from "../components/OrderTracker";
import { groupApi, type Dish, type Group } from "../groupApi";

const POLL_MS = 4000;

export function GroupPage({ code }: { code: string }) {
  const api = useMemo(() => groupApi(code), [code]);
  const [group, setGroup] = useState<Group | null>(null);
  const [menu, setMenu] = useState<Dish[]>([]);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  const run = useCallback(async (action: () => Promise<unknown>) => {
    try {
      await action();
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  const refresh = useCallback(() => run(async () => setGroup(await api.view())), [api, run]);

  // Friends see each other's dishes by polling; it stops once the order is placed.
  const open = group?.status !== "PLACED";
  useEffect(() => {
    refresh();
    if (!open) return;
    const timer = setInterval(refresh, POLL_MS);
    return () => clearInterval(timer);
  }, [refresh, open]);

  const joined = group?.joined ?? false;
  useEffect(() => {
    if (joined) run(async () => setMenu(await api.menu()));
  }, [api, joined, run]);

  if (!group) return <p className="p-8 text-center">{error || "Opening the group order…"}</p>;

  const mine = group.members.find((m) => m.you)?.items ?? [];
  const quantity = (dishId: string) => mine.find((i) => i.dish_id === dishId)?.quantity ?? 0;
  const set = (dishId: string, to: number) =>
    run(async () => setGroup(await api.setItem(dishId, to)));
  const safe = menu.filter((d) => d.blocked_reasons.length === 0);
  const editable = group.status === "OPEN" && !group.expired;

  return (
    <main className="min-h-0 flex-1 overflow-y-auto py-6">
      <div className="mx-auto max-w-xl space-y-4">
        <div>
          <h1 className="text-2xl font-bold">Group order from {group.restaurant_name}</h1>
          {group.expired && <p className="text-bad">This link has expired.</p>}
        </div>
        {group.is_host && editable && (
          <button
            className="btn-quiet"
            onClick={() =>
              run(async () => {
                await navigator.clipboard.writeText(window.location.href);
                setCopied(true);
              })
            }
          >
            {copied ? "Link copied" : "Copy invite link"}
          </button>
        )}

        <section aria-label="Everyone's dishes" className="card space-y-2">
          {group.members.map((member, index) => (
            <div key={index}>
              <p className="text-sm font-semibold">
                {member.name}
                {member.you && " (you)"}
              </p>
              {member.items.length === 0 && <p className="text-sm text-muted">Nothing yet.</p>}
              {member.items.map((item) => (
                <p key={item.dish_id} className="flex justify-between text-sm">
                  <span>
                    {item.quantity} × {item.name}
                  </span>
                  <span>₹{item.line_total}</span>
                </p>
              ))}
            </div>
          ))}
          <p className="flex justify-between border-t border-line pt-2 font-bold">
            <span>Total</span>
            <span data-testid="group-total">₹{group.total}</span>
          </p>
        </section>

        {error && (
          <p role="alert" className="text-sm text-bad">
            {error}
          </p>
        )}
        {group.status === "PLACED" &&
          (group.is_host && group.order ? (
            <OrderTracker initial={group.order} />
          ) : (
            <p role="status" className="card font-semibold">
              The host placed the order. Status: {group.order?.status.replaceAll("_", " ")}.
            </p>
          ))}
        {group.is_host && editable && (
          <GroupCheckout api={api} total={group.total} onDone={refresh} />
        )}
        {!group.joined && editable && <GroupJoin onJoin={(b) => run(() => api.join(b).then(refresh))} />}

        {group.joined && editable && (
          <section aria-label="Menu" className="space-y-2">
            <h2 className="text-lg font-bold">Add your dishes</h2>
            <p className="text-xs text-muted">
              Showing {safe.length} of {menu.length} dishes that fit your diet and allergies.
            </p>
            <ul className="space-y-2">
              {safe.map((dish) => (
                <li key={dish.dish_id} className="card flex items-center justify-between gap-3">
                  <span>
                    <span className="font-medium">{dish.name}</span>
                    <span className="block text-xs text-muted">₹{dish.price}</span>
                  </span>
                  <span className="flex items-center gap-2">
                    {quantity(dish.dish_id) > 0 && (
                      <>
                        <button
                          className="btn-quiet"
                          aria-label={`Remove one ${dish.name}`}
                          onClick={() => set(dish.dish_id, quantity(dish.dish_id) - 1)}
                        >
                          −
                        </button>
                        <span>{quantity(dish.dish_id)}</span>
                      </>
                    )}
                    <button
                      className="btn-quiet"
                      aria-label={`Add ${dish.name}`}
                      onClick={() => set(dish.dish_id, quantity(dish.dish_id) + 1)}
                    >
                      +
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </main>
  );
}
