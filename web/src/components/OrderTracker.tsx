import { useEffect, useState } from "react";
import { api, type Order } from "../api";

const STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
const LABELS = ["Placed", "Accepted", "Preparing", "On the way", "Delivered"];

/** Live status pushed by the server over SSE. */
export function OrderTracker({ initial }: { initial: Order }) {
  const [order, setOrder] = useState(initial);
  const [error, setError] = useState("");

  useEffect(() => {
    const source = new EventSource(`/api/orders/${initial.order_id}/events`);
    source.addEventListener("order_status", (event) => {
      const next: Order = JSON.parse((event as MessageEvent).data);
      setOrder(next);
      if (next.status === "DELIVERED" || next.status === "CANCELLED") source.close();
    });
    return () => source.close();
  }, [initial.order_id]);

  async function cancel() {
    const result = await api<{ ok: boolean; message: string; order: Order | null }>(
      `/api/orders/${order.order_id}/cancel`,
      "POST",
    ).catch((e) => ({ ok: false, message: e.message as string, order: null }));
    if (result.order) setOrder(result.order);
    setError(result.ok ? "" : result.message);
  }

  const reached = STEPS.indexOf(order.status);
  const cancellable = order.status === "PLACED" || order.status === "ACCEPTED";

  return (
    <section aria-label={`Order ${order.order_id}`} className="card" data-testid="tracker">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="font-bold">Order #{order.order_id}</h3>
        <span className="text-sm text-muted">
          ₹{order.total} · {order.restaurant_name}
        </span>
      </div>
      {order.status === "CANCELLED" ? (
        <p className="mt-2 font-semibold text-bad">Cancelled</p>
      ) : (
        <ol className="mt-3 grid grid-cols-5 gap-1" aria-live="polite">
          {LABELS.map((label, index) => (
            <li
              key={label}
              aria-current={index === reached ? "step" : undefined}
              className={`border-t-4 pt-1 text-center text-[11px] leading-tight sm:text-xs ${
                index <= reached ? "border-good font-semibold" : "border-line text-muted"
              }`}
            >
              {label}
            </li>
          ))}
        </ol>
      )}
      <p className="sr-only" data-testid="order-status">
        {order.status}
      </p>
      {cancellable && (
        <button className="btn-quiet mt-3" onClick={cancel}>
          Cancel order
        </button>
      )}
      {error && <p className="mt-2 text-sm text-bad">{error}</p>}
    </section>
  );
}
