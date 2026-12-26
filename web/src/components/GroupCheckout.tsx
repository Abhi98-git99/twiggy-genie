import { useState } from "react";
import type { groupApi } from "../groupApi";

type Shown = Awaited<ReturnType<ReturnType<typeof groupApi>["preview"]>> & { second?: boolean };

/** The host reviews the exact order, then confirms: twice above ₹2,000. */
export function GroupCheckout({
  api,
  total,
  onDone,
}: {
  api: ReturnType<typeof groupApi>;
  total: number;
  onDone: () => void;
}) {
  const [shown, setShown] = useState<Shown | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setShown(null);
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const review = () => run(async () => setShown(await api.preview()));
  const confirm = () =>
    run(async () => {
      const result = await api.place(shown!.confirmation_id);
      if (result.placed) return onDone();
      setShown({ ...shown!, confirmation_id: result.confirmation_id!, second: true });
    });

  // A friend added something after the review: the shown total is no longer the order.
  const stale = shown !== null && shown.total !== total;

  return (
    <div className="space-y-2">
      {shown && !stale ? (
        <section aria-label="Order preview" className="card space-y-2" data-testid="group-preview">
          <p className="font-semibold">
            Total ₹{shown.total}, about {shown.eta_minutes} min to {shown.address}.
          </p>
          {shown.warnings.map((w) => (
            <p key={w} className="text-sm text-bad">
              {w}
            </p>
          ))}
          {shown.second && (
            <p role="alert" className="text-sm font-semibold text-bad">
              This is above ₹2,000. Confirm once more to place it.
            </p>
          )}
          <button className="btn w-full" disabled={busy} onClick={confirm}>
            {shown.second ? "Yes, place it" : "Confirm order"}
          </button>
        </section>
      ) : (
        <button className="btn w-full" disabled={busy || total === 0} onClick={review}>
          Review order
        </button>
      )}
      {error && (
        <p role="alert" className="text-sm text-bad">
          {error}
        </p>
      )}
    </div>
  );
}
