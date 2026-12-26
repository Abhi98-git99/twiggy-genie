import type { Preview } from "../api";

type Props = { preview: Preview; busy: boolean; onConfirm: () => void; onChange: () => void };

export function PreviewCard({ preview, busy, onConfirm, onChange }: Props) {
  const { cart } = preview;
  return (
    <section aria-label="Order preview" className="card border-2 border-accent" data-testid="preview">
      <h3 className="text-lg font-bold">
        {preview.second ? "Confirm once more" : "Check your order"}
      </h3>
      <p className="text-sm text-muted">{cart.restaurant_name}</p>
      <ul className="my-2 space-y-1">
        {cart.items.map((item) => (
          <li key={item.dish_id} className="flex justify-between gap-3">
            <span>
              {item.quantity} × {item.name}
            </span>
            <span className="tabular-nums">₹{item.line_total}</span>
          </li>
        ))}
      </ul>
      <p className="flex justify-between border-t border-line pt-2 text-lg font-bold">
        <span>Total</span>
        <span className="tabular-nums">₹{cart.total}</span>
      </p>
      <p className="text-sm text-muted">
        About {cart.eta_minutes} min to {preview.address}
      </p>
      {cart.warnings.map((warning) => (
        <p key={warning} className="mt-1 text-sm font-medium text-bad">
          {warning.replace("OVER_BUDGET: ", "")}
        </p>
      ))}
      {preview.requires_second_confirmation && (
        <p className="mt-1 text-sm font-medium text-bad">
          Above ₹2,000, so you will confirm twice.
        </p>
      )}
      <div className="mt-3 flex gap-2">
        <button className="btn flex-1" disabled={busy} onClick={onConfirm}>
          {preview.second ? `Yes, place ₹${cart.total}` : "Confirm"}
        </button>
        <button className="btn-quiet" disabled={busy} onClick={onChange}>
          Change
        </button>
      </div>
    </section>
  );
}
